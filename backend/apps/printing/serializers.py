from rest_framework import serializers

from .models import PrintJob


class PrintJobSerializer(serializers.ModelSerializer):
    file_name = serializers.CharField(
        source="order_file.file_name", read_only=True, default=None
    )

    class Meta:
        model = PrintJob
        fields = [
            "id", "order", "order_file", "file_name", "epson_job_id",
            "printer_name", "print_mode", "print_settings_snapshot",
            "status", "epson_status", "pages_snapshot",
            "output_pages_snapshot", "run_id", "segment_index",
            "copy_index", "segment_count", "is_reprint", "pages_printed",
            "error_message", "last_error_code", "stage", "attempt_count",
            "next_retry_at", "cancel_requested", "remote_status_at",
            "submitted_at", "completed_at", "created_at",
        ]


class PrintJobListSerializer(PrintJobSerializer):
    """Compact paginated printer-job payload."""

    status_display = serializers.CharField(source="get_status_display", read_only=True)
    is_printer_cancelled = serializers.BooleanField(read_only=True)
    pages_label = serializers.CharField(read_only=True)
    pages_snapshot = serializers.ListField(child=serializers.IntegerField(), read_only=True)

    class Meta(PrintJobSerializer.Meta):
        fields = [
            "id", "order", "order_file", "file_name", "epson_job_id",
            "printer_name", "print_mode", "status", "status_display",
            "epson_status", "pages_printed", "pages_snapshot", "pages_label",
            "print_settings_snapshot", "run_id", "segment_index", "copy_index",
            "segment_count", "is_reprint", "is_printer_cancelled",
            "error_message", "last_error_code", "stage", "attempt_count",
            "next_retry_at", "cancel_requested", "remote_status_at",
            "submitted_at", "completed_at", "created_at",
        ]