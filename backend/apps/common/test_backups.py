import base64
import hashlib
import io
import json
import os
import tarfile
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from tools import backup_common as common
from tools.backup import create_backup
from tools.restore import restore_bundle


class BackupRestoreTests(SimpleTestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="printservice-backup-tests-")
        self.root = Path(self.temporary.name)
        self.media = self.root / "media"
        self.media.mkdir()
        (self.media / "orders").mkdir()
        (self.media / "orders" / "original.pdf").write_bytes(b"%PDF-1.7\noriginal")
        (self.media / "empty").mkdir()
        self.output = self.root / "local-backups"
        self.offsite = self.root / "offsite-backups"
        self.key = os.urandom(32)
        self.db_config = {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": "printservice",
            "USER": "printservice",
            "PASSWORD": "never-put-this-password-in-a-backup",
            "HOST": "database.internal",
            "PORT": "5432",
        }
        self.now = datetime(2026, 11, 29, 2, 0, tzinfo=timezone.utc)
        self.financial_totals = {
            "orders": 12,
            "order_subtotal_cents": 120000,
            "order_amount_paid_cents": 90000,
            "payments": 10,
            "paid_payment_cents": 90000,
            "sales_entries": 14,
            "sales_payment_cents": 90000,
            "sales_refund_cents": 5000,
        }

    def tearDown(self):
        self.temporary.cleanup()

    def _dump_database(self, path, _config):
        path.write_bytes(b"PGDMP\x01custom-format-test-dump")

    def _create_backup(self, *, now=None, identifier="deadbeef", retention_days=30, minimum_keep=7):
        with (
            patch("tools.backup.database_stats", return_value={
                "server_version": "16.4",
                "table_count": 42,
                "migration_count": 137,
                "financial_totals": self.financial_totals,
            }),
            patch("tools.backup.assert_pg_dump_version"),
            patch("tools.backup.run_pg_dump", side_effect=self._dump_database),
        ):
            return create_backup(
                output_directory=self.output,
                offsite_destination=self.offsite,
                media_root=self.media,
                db_config=self.db_config,
                raw_key=self.key,
                now=now or self.now,
                identifier=identifier,
                retention_days=retention_days,
                minimum_keep=minimum_keep,
            )

    def test_complete_round_trip_verifies_database_media_and_offsite_copy(self):
        result = self._create_backup()
        bundle = Path(result["local_bundle"])
        offsite_bundle = Path(result["offsite_bundle"])

        self.assertEqual(result["status"], "backup_complete")
        self.assertEqual(result["media_files"], 1)
        self.assertTrue((bundle / common.MANIFEST_NAME).is_file())
        self.assertTrue((offsite_bundle / common.PAYLOAD_NAME).is_file())
        self.assertEqual(
            common.sha256_file(bundle / common.PAYLOAD_NAME),
            common.sha256_file(offsite_bundle / common.PAYLOAD_NAME),
        )

        manifest_text = (bundle / common.MANIFEST_NAME).read_text(encoding="utf-8")
        self.assertNotIn(self.db_config["PASSWORD"], manifest_text)
        self.assertNotIn(base64.urlsafe_b64encode(self.key).decode(), manifest_text)
        self.assertIn('"secret_values_included":false', manifest_text)
        self.assertIn("FIELD_ENCRYPTION_KEY", manifest_text)

        with tempfile.TemporaryDirectory() as staging:
            manifest, database_dump, media_root = common.unpack_bundle(bundle, self.key, Path(staging))
            self.assertEqual(manifest["database"]["table_count"], 42)
            self.assertEqual(manifest["database"]["financial_totals"], self.financial_totals)
            self.assertEqual(database_dump.read_bytes(), b"PGDMP\x01custom-format-test-dump")
            self.assertEqual(
                (media_root / "orders" / "original.pdf").read_bytes(),
                b"%PDF-1.7\noriginal",
            )
            self.assertTrue((media_root / "empty").is_dir())
            self.assertEqual(common.summarize_media(media_root), common.summarize_media(self.media))

    def test_verify_only_does_not_require_database_or_restore_targets(self):
        result = self._create_backup()
        verified = restore_bundle(
            result["local_bundle"],
            self.key,
            None,
            verify_only=True,
        )
        self.assertEqual(verified["status"], "backup_verified")
        self.assertEqual(verified["database_migrations"], 137)
        self.assertEqual(verified["media_files"], 1)

    def test_staged_restore_installs_database_and_media(self):
        backup = self._create_backup()
        target_media = self.root / "restored-media"
        with (
            patch("tools.restore.target_database_table_count", return_value=0) as table_count,
            patch("tools.restore.run_pg_restore") as pg_restore,
            patch("tools.restore.database_stats", return_value={
                "server_version": "16.4",
                "table_count": 42,
                "migration_count": 137,
                "financial_totals": self.financial_totals,
            }),
        ):
            restored = restore_bundle(
                backup["local_bundle"],
                self.key,
                self.db_config,
                database_name="printservice_restore_drill",
                media_directory=target_media,
            )

        self.assertEqual(restored["status"], "restore_complete")
        self.assertEqual(restored["restored_database"], "printservice_restore_drill")
        self.assertEqual((target_media / "orders" / "original.pdf").read_bytes(), b"%PDF-1.7\noriginal")
        table_count.assert_called_once_with(self.db_config, "printservice_restore_drill")
        self.assertEqual(pg_restore.call_args.args[2], "printservice_restore_drill")

    def test_restore_refuses_source_database_and_non_empty_media(self):
        backup = self._create_backup()
        with patch("tools.restore.target_database_table_count") as table_count:
            with self.assertRaises(common.ToolError) as source_error:
                restore_bundle(
                    backup["local_bundle"],
                    self.key,
                    self.db_config,
                    database_name="printservice",
                    media_directory=self.root / "restored-media",
                )
        self.assertEqual(source_error.exception.code, "source_database_target")
        table_count.assert_not_called()

        non_empty_media = self.root / "non-empty-media"
        non_empty_media.mkdir()
        (non_empty_media / "keep.txt").write_text("keep", encoding="utf-8")
        with patch("tools.restore.target_database_table_count") as table_count:
            with self.assertRaises(common.ToolError) as media_error:
                restore_bundle(
                    backup["local_bundle"],
                    self.key,
                    self.db_config,
                    database_name="printservice_restore_drill",
                    media_directory=non_empty_media,
                )
        self.assertEqual(media_error.exception.code, "media_target_not_empty")
        table_count.assert_not_called()

    def test_restore_refuses_non_empty_target_database(self):
        backup = self._create_backup()
        with (
            patch("tools.restore.target_database_table_count", return_value=3),
            patch("tools.restore.run_pg_restore") as pg_restore,
        ):
            with self.assertRaises(common.ToolError) as error:
                restore_bundle(
                    backup["local_bundle"],
                    self.key,
                    self.db_config,
                    database_name="printservice_restore_drill",
                    media_directory=self.root / "restored-media",
                )
        self.assertEqual(error.exception.code, "target_database_not_empty")
        pg_restore.assert_not_called()
        self.assertFalse((self.root / "restored-media").exists())

    def test_ciphertext_tampering_is_rejected_before_extraction(self):
        backup = self._create_backup()
        bundle = Path(backup["local_bundle"])
        payload = bundle / common.PAYLOAD_NAME
        payload.write_bytes(payload.read_bytes()[:-1] + b"X")
        with self.assertRaises(common.ToolError) as error:
            restore_bundle(bundle, self.key, None, verify_only=True)
        self.assertEqual(error.exception.code, "payload_checksum_mismatch")

    def test_authenticated_encryption_rejects_modified_ciphertext(self):
        source = self.root / "plain.tar"
        source.write_bytes(b"authenticated-content" * 1000)
        encrypted = self.root / "payload.enc"
        size, digest = common.encrypt_file(source, encrypted, self.key)
        encrypted_bytes = bytearray(encrypted.read_bytes())
        encrypted_bytes[100] ^= 1
        encrypted.write_bytes(encrypted_bytes)

        with tempfile.TemporaryDirectory() as staging:
            with self.assertRaises(common.ToolError) as error:
                common.decrypt_file(
                    encrypted,
                    Path(staging) / "payload.tar",
                    self.key,
                    expected_size=size,
                )
        self.assertEqual(error.exception.code, "payload_authentication_failed")
        self.assertEqual(len(b"authenticated-content" * 1000), size)
        self.assertEqual(common.sha256_file(source), digest)

    def test_manifest_tampering_and_wrong_key_are_rejected(self):
        backup = self._create_backup()
        bundle = Path(backup["local_bundle"])
        manifest_path = bundle / common.MANIFEST_NAME
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["database"]["table_count"] = 999
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

        with self.assertRaises(common.ToolError) as tamper_error:
            common.verify_bundle_files(bundle, self.key)
        self.assertEqual(tamper_error.exception.code, "manifest_authentication_failed")

        other_backup = self._create_backup(identifier="cafebabe")
        with self.assertRaises(common.ToolError) as key_error:
            common.verify_bundle_files(Path(other_backup["local_bundle"]), os.urandom(32))
        self.assertEqual(key_error.exception.code, "wrong_backup_key")

    def test_archive_path_traversal_windows_drives_and_links_are_rejected(self):
        for index, (member_type, member_name) in enumerate((
            (tarfile.REGTYPE, "../escape.txt"),
            (tarfile.REGTYPE, "C:/escape.txt"),
            (tarfile.SYMTYPE, "media/link"),
        )):
            archive_path = self.root / f"unsafe-{index}.tar"
            with tarfile.open(archive_path, "w") as archive:
                directory = tarfile.TarInfo("media")
                directory.type = tarfile.DIRTYPE
                archive.addfile(directory)
                member = tarfile.TarInfo(member_name)
                member.type = member_type
                member.linkname = "/etc/passwd" if member_type == tarfile.SYMTYPE else ""
                member.size = 4 if member_type == tarfile.REGTYPE else 0
                archive.addfile(member, io.BytesIO(b"evil") if member.size else None)

            manifest = {
                "payload": {"plaintext_size": archive_path.stat().st_size},
                "database": {"size": 0, "sha256": common.sha256_file(archive_path)},
                "media": {
                    "file_count": 0,
                    "directory_count": 1,
                    "total_bytes": 0,
                    "sha256": hashlib.sha256().hexdigest(),
                },
            }
            destination = self.root / f"extracted-{index}"
            with self.assertRaises(common.ToolError) as error:
                common.extract_payload_safely(archive_path, destination, manifest)
            self.assertEqual(error.exception.code, "unsafe_archive")
            self.assertFalse((self.root / "escape.txt").exists())

    def test_retention_keeps_minimum_and_newer_bundles(self):
        self._create_backup(
            now=self.now - timedelta(days=2),
            identifier="00000001",
            retention_days=1,
            minimum_keep=1,
        )
        self._create_backup(
            now=self.now - timedelta(days=1),
            identifier="00000002",
            retention_days=1,
            minimum_keep=1,
        )
        latest = self._create_backup(
            now=self.now,
            identifier="00000003",
            retention_days=1,
            minimum_keep=1,
        )

        local_names = {path.name for path in self.output.iterdir() if path.is_dir()}
        self.assertEqual(len(local_names), 2)
        self.assertIn(Path(latest["local_bundle"]).name, local_names)
        self.assertEqual(len([path for path in self.offsite.iterdir() if path.is_dir()]), 3)

    def test_retention_preserves_unauthenticated_candidates(self):
        backup = self._create_backup(
            now=self.now - timedelta(days=100),
            identifier="00000001",
            retention_days=1,
            minimum_keep=1,
        )
        bundle = Path(backup["local_bundle"])
        (bundle / common.MANIFEST_NAME).write_text("{}", encoding="utf-8")
        deleted, invalid = common.enforce_retention(
            self.output,
            self.key,
            retention_days=1,
            minimum_keep=1,
            now=self.now,
        )
        self.assertEqual(deleted, [])
        self.assertEqual(invalid, 1)
        self.assertTrue(bundle.exists())

    def test_retention_preserves_corrupted_payload_candidates(self):
        backup = self._create_backup(
            now=self.now - timedelta(days=100),
            identifier="00000001",
            retention_days=1,
            minimum_keep=1,
        )
        bundle = Path(backup["local_bundle"])
        payload = bundle / common.PAYLOAD_NAME
        payload.write_bytes(payload.read_bytes()[:-1] + b"X")
        deleted, invalid = common.enforce_retention(
            self.output,
            self.key,
            retention_days=1,
            minimum_keep=1,
            now=self.now,
        )
        self.assertEqual(deleted, [])
        self.assertEqual(invalid, 1)
        self.assertTrue(bundle.exists())

    def test_offsite_destination_cannot_be_local_output_or_nested(self):
        with self.assertRaises(common.ToolError) as error:
            create_backup(
                output_directory=self.output,
                offsite_destination=self.output / "offsite",
                media_root=self.media,
                db_config=self.db_config,
                raw_key=self.key,
            )
        self.assertEqual(error.exception.code, "invalid_offsite_destination")

    def test_media_root_cannot_overlap_backup_storage(self):
        cases = (
            (self.media, self.offsite),
            (self.media / "backups", self.offsite),
            (self.root, self.root.parent / f"{self.root.name}-offsite"),
        )
        for output_directory, offsite_destination in cases:
            with self.subTest(output=output_directory, offsite=offsite_destination):
                with self.assertRaises(common.ToolError) as error:
                    create_backup(
                        output_directory=output_directory,
                        offsite_destination=offsite_destination,
                        media_root=self.media,
                        db_config=self.db_config,
                        raw_key=self.key,
                    )
                self.assertEqual(error.exception.code, "invalid_media_root")

    def test_restore_rejects_financial_total_mismatch_before_media_install(self):
        backup = self._create_backup()
        changed_totals = {**self.financial_totals, "sales_refund_cents": 999999}
        target_media = self.root / "restored-media"
        with (
            patch("tools.restore.target_database_table_count", return_value=0),
            patch("tools.restore.run_pg_restore"),
            patch("tools.restore.database_stats", return_value={
                "server_version": "16.4",
                "table_count": 42,
                "migration_count": 137,
                "financial_totals": changed_totals,
            }),
        ):
            with self.assertRaises(common.ToolError) as error:
                restore_bundle(
                    backup["local_bundle"],
                    self.key,
                    self.db_config,
                    database_name="printservice_restore_drill",
                    media_directory=target_media,
                )
        self.assertEqual(error.exception.code, "database_verification_failed")
        self.assertFalse(target_media.exists())

    def test_offsite_failure_keeps_local_bundle_and_removes_staging(self):
        with patch(
            "tools.backup.copy_to_offsite",
            side_effect=common.ToolError("offsite_copy_failed", "Offsite copy failed."),
        ):
            with self.assertRaises(common.ToolError) as error:
                self._create_backup()
        self.assertEqual(error.exception.code, "offsite_copy_failed")
        local_bundles = [path for path in self.output.iterdir() if path.is_dir()]
        self.assertEqual(len(local_bundles), 1)
        self.assertTrue((local_bundles[0] / common.MANIFEST_NAME).is_file())
        self.assertFalse(any(path.name.startswith(".") for path in self.output.iterdir()))
        self.assertEqual(list(self.offsite.iterdir()), [])

    def test_encryption_key_loading_requires_exactly_one_valid_key(self):
        encoded = base64.urlsafe_b64encode(self.key).decode()
        with patch.dict(
            os.environ,
            {"BACKUP_ENCRYPTION_KEY": encoded, "BACKUP_ENCRYPTION_KEY_FILE": ""},
            clear=True,
        ):
            self.assertEqual(common.load_encryption_key(), self.key)
        with patch.dict(
            os.environ,
            {"BACKUP_ENCRYPTION_KEY": encoded, "BACKUP_ENCRYPTION_KEY_FILE": "/secret/key"},
            clear=True,
        ):
            with self.assertRaises(common.ToolError) as error:
                common.load_encryption_key()
        self.assertEqual(error.exception.code, "invalid_backup_key")

    def test_database_metadata_includes_financial_totals(self):
        metadata = {
            "server_version": "16.4",
            "table_count": 42,
            "migration_count": 137,
            "financial_totals": self.financial_totals,
        }
        with patch("tools.backup_common._query_database", return_value=json.dumps(metadata)):
            stats = common.database_stats(self.db_config)
        self.assertEqual(stats["financial_totals"], self.financial_totals)

    def test_postgres_client_options_are_valid_for_each_tool(self):
        dump_command = common._postgres_command("pg_dump", self.db_config)
        restore_command = common._postgres_command("pg_restore", self.db_config, "staging")
        self.assertNotIn("--no-psqlrc", dump_command)
        self.assertNotIn("--no-psqlrc", restore_command)
        self.assertIn("staging", restore_command)
        self.assertNotIn(self.db_config["PASSWORD"], " ".join(dump_command))

    def test_target_database_object_check_includes_sequences(self):
        with patch("tools.backup_common._query_database", return_value="0") as query:
            self.assertEqual(common.target_database_table_count(self.db_config, "staging"), 0)
        self.assertIn("'S'", query.call_args.args[2])
