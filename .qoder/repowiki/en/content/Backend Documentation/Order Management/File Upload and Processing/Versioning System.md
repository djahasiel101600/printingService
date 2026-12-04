# Versioning System

<cite>
**Referenced Files in This Document**
- [models.py](file://backend/apps/orders/models.py)
- [views.py](file://backend/apps/orders/views.py)
- [print_prep.py](file://backend/apps/orders/services/print_prep.py)
- [0004_orderfile_current_version_orderfileversion.py](file://backend/apps/orders/migrations/0004_orderfile_current_version_orderfileversion.py)
- [retention.py](file://backend/apps/orders/services/retention.py)
</cite>

## Table of Contents
1. [Introduction](#introduction)
2. [Project Structure](#project-structure)
3. [Core Components](#core-components)
4. [Architecture Overview](#architecture-overview)
5. [Detailed Component Analysis](#detailed-component-analysis)
6. [Dependency Analysis](#dependency-analysis)
7. [Performance Considerations](#performance-considerations)
8. [Troubleshooting Guide](#troubleshooting-guide)
9. [Conclusion](#conclusion)

## Introduction
This document explains the file versioning system used by the printing service. It focuses on how customer uploads are captured as immutable snapshots, how the current active file is tracked, and how derived artifacts such as edited or final print files are safely discarded when a new version is created. The goal is to make the behavior clear for both developers and operators who need to understand history preservation, storage paths, and cleanup responsibilities.

## Project Structure
The versioning logic lives primarily in the orders application:
- Data model definitions for live files and archived versions
- View logic that performs re-uploads, creates version snapshots, and updates the live row
- Print preparation services that invalidate derived artifacts when source data changes
- Migration metadata that enforces version uniqueness
- Retention utilities for orphaned and expired artifact cleanup

```mermaid
graph TB
A["OrderFile<br/>Live upload + derived artifacts"] --> B["OrderFileVersion<br/>Immutable snapshot"]
A --> C["edited_file<br/>Customer edits / rendered PDF"]
A --> D["final_file<br/>Shop-prepared print output"]
E["Re-upload view<br/>Archives old bytes"] --> B
E --> A
F["Print preparation<br/>Source signature includes current_version"] --> D
G["Retention cleanup<br/>Orphaned/expired files"] --> A
G --> B
```

**Diagram sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

**Section sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

## Core Components
- OrderFile represents the currently active upload plus derived artifacts:
  - file: original customer upload
  - edited_file: edited or rendered content
  - final_file: shop-prepared printable output
  - edit_actions: chronological list of applied edits
  - page_selection: pages kept for printing
  - current_version: integer counter bumped on each re-upload
- OrderFileVersion captures an immutable snapshot of the previous upload and its quote-relevant metadata:
  - order_file: back-reference to the live OrderFile
  - version_number: unique per OrderFile
  - file: archived original bytes
  - file_name, file_type, content_type, size, page_count, edit_actions, uploaded_by, created_at

Key behaviors:
- Re-uploading archives the previous file into OrderFileVersion and replaces the live OrderFile fields.
- Derived artifacts (edited_file, final_file) are cleared because they depend on the prior bytes.
- current_version increments after the archive and replacement.
- The version_number constraint guarantees no duplicate versions for the same OrderFile.

**Section sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)

## Architecture Overview
The versioning flow centers on a controlled re-upload path that preserves history while keeping the live row lean.

```mermaid
sequenceDiagram
participant Client as "Client"
participant View as "Re-upload View"
participant Storage as "Storage"
participant DB as "Django ORM"
participant Prep as "Print Preparation"
Client->>View : POST revised file
View->>DB : Read live OrderFile
View->>Storage : Stage old file bytes
View->>Storage : Activate archived name under versions/
View->>DB : Create OrderFileVersion(snapshot)
View->>Storage : Activate new file under original/
View->>DB : Update OrderFile fields<br/>clear edited_file/final_file<br/>reset edit_actions/page_selection/color_analysis<br/>increment current_version
View->>Prep : Trigger processing/render/rebuild
Prep-->>View : Processing status updated
View-->>Client : Updated order response
```

**Diagram sources**
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [print_prep.py:265-284](file://backend/apps/orders/services/print_prep.py#L265-L284)

## Detailed Component Analysis

### OrderFileVersion Model
OrderFileVersion is an immutable record of a superseded upload. It stores only the original bytes and the metadata needed to reconstruct quotes and audit history. Derived artifacts are intentionally excluded from the snapshot because they can be regenerated from the source and would otherwise become stale.

Important characteristics:
- Uniqueness: A database-level UniqueConstraint enforces one version_number per OrderFile.
- Ordering: Rows are ordered by version_number for predictable listing.
- Archival path: Files are stored under a per-order, per-file, per-version directory pattern.
- Auditability: Uploaded_by links the archival to a user; created_at records when the snapshot was made.

```mermaid
classDiagram
class OrderFile {
+order
+file
+edited_file
+final_file
+file_name
+file_type
+content_type
+size
+checksum
+processing_status
+page_count
+color_analysis
+color_page_overrides
+edit_actions
+page_selection
+replaced_by_admin
+rendered_by_admin
+current_version
+uploaded_at
}
class OrderFileVersion {
+order_file
+version_number
+file
+file_name
+file_type
+content_type
+size
+page_count
+edit_actions
+uploaded_by
+created_at
}
OrderFile "1" --> "many" OrderFileVersion : "versions"
```

**Diagram sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)

**Section sources**
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [0004_orderfile_current_version_orderfileversion.py:30-42](file://backend/apps/orders/migrations/0004_orderfile_current_version_orderfileversion.py#L30-L42)

### Current Version Tracking
OrderFile.current_version is the authoritative pointer to the latest revision. It starts at 1 and is incremented during re-upload after the previous bytes have been archived. Services that build or validate derived artifacts include current_version in their identity signatures so that any change in the source triggers regeneration.

Practical implications:
- Re-upload increments current_version and clears derived artifacts.
- Prepared artifacts check the source signature including current_version before reuse.
- Resubmission requires at least one file with current_version greater than 1, ensuring revisions are meaningful.

**Section sources**
- [models.py:333-334](file://backend/apps/orders/models.py#L333-L334)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [views.py:1703-1708](file://backend/apps/orders/views.py#L1703-L1708)

### Edit Actions and History Preservation
Edit actions are recorded as a JSON array describing operations like crop, resize, center, split, and render. They provide a chronological record of modifications applied to the current source. When a new version is created:
- The previous edit_actions are preserved in the OrderFileVersion snapshot.
- The live OrderFile’s edit_actions are reset because the new source has no prior edits.
- Page selection and color analysis are also reset, since they apply to the previous source.

This design ensures that historical edits remain attached to the exact bytes they were applied to, while the live row stays consistent with the newest upload.

**Section sources**
- [models.py:319-320](file://backend/apps/orders/models.py#L319-L320)
- [models.py:446](file://backend/apps/orders/models.py#L446)
- [views.py:1695-1699](file://backend/apps/orders/views.py#L1695-L1699)

### Version Creation During Re-uploads
When a client re-uploads a file:
1. The current file bytes are staged and activated under the versions storage path.
2. An OrderFileVersion row is created with the archived file and relevant metadata.
3. The live OrderFile is updated with the new file, name, type, content type, size, checksum, and page count.
4. Derived artifacts and edit-related fields are cleared.
5. current_version is incremented.
6. Processing is triggered synchronously or asynchronously depending on configuration.
7. An order status history entry and activity log record capture the event.

```mermaid
flowchart TD
Start(["Start Re-upload"]) --> Archive["Archive current file bytes<br/>Create OrderFileVersion"]
Archive --> Replace["Activate new file under original/<br/>Update OrderFile fields"]
Replace --> Clear["Clear edited_file/final_file<br/>Reset edit_actions/page_selection/color_analysis"]
Clear --> Bump["Increment current_version"]
Bump --> Process{"Async processing enabled?"}
Process --> |Yes| Queue["Queue order processing"]
Process --> |No| Sync["Render if needed<br/>Ensure analysis<br/>Rebuild print file"]
Queue --> Log["Record status history and activity"]
Sync --> Log
Log --> End(["End"])
```

**Diagram sources**
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [views.py:1710-1728](file://backend/apps/orders/views.py#L1710-L1728)

**Section sources**
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [views.py:1710-1728](file://backend/apps/orders/views.py#L1710-L1728)

### Restoration of Previous Versions
The repository does not expose a dedicated “restore” endpoint that swaps a previous OrderFileVersion back into the live OrderFile. Instead, restoration is achieved by re-uploading the archived bytes as a new revision:
- Retrieve the archived file from the versions storage path associated with the desired version.
- Upload it through the normal re-upload flow.
- The system archives the current bytes and creates a new OrderFileVersion, then sets the uploaded bytes as the live file and increments current_version.

This approach keeps the history linear and avoids mutating existing snapshots.

**Section sources**
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)

### Cleanup of Obsolete Artifacts
Derived artifacts tied to a superseded version are discarded when the live row is replaced:
- edited_file and final_file are set to None during re-upload.
- Old storage names are scheduled for deletion after the transaction commits.
- Retention utilities provide orphan cleanup and expiration purging for files that are no longer referenced.

```mermaid
flowchart TD
Start(["Version Change"]) --> ClearFields["Clear edited_file/final_file"]
ClearFields --> ScheduleDelete["Schedule deletion of old storage names"]
ScheduleDelete --> Commit{"Transaction committed?"}
Commit --> |Yes| Delete["Delete obsolete files"]
Commit --> |No| Rollback["Rollback and discard staged uploads"]
Delete --> Retention["Retention cleanup runs periodically"]
Retention --> End(["Clean state"])
```

**Diagram sources**
- [views.py:1695-1708](file://backend/apps/orders/views.py#L1695-L1708)
- [views.py:1742-1755](file://backend/apps/orders/views.py#L1742-L1755)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

**Section sources**
- [views.py:1695-1708](file://backend/apps/orders/views.py#L1695-L1708)
- [views.py:1742-1755](file://backend/apps/orders/views.py#L1742-L1755)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

### Relationship Between Versions and Derived Artifacts
Derived artifacts are always tied to the current source:
- edited_file may hold a rendered or edited PDF generated from the current upload.
- final_file holds the shop-prepared printable output based on paper settings and page selection.
- Both are invalidated when the source changes, ensuring consumers never print stale output.

The print preparation service validates prepared artifacts using a source signature that includes:
- Storage name and size of the effective source
- Checksum of the source content
- Count of customer edits
- current_version

If any of these change, the prepared artifact is considered stale and rebuilt.

**Section sources**
- [models.py:297-300](file://backend/apps/orders/models.py#L297-L300)
- [models.py:391-398](file://backend/apps/orders/models.py#L391-L398)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [print_prep.py:265-284](file://backend/apps/orders/services/print_prep.py#L265-L284)

## Dependency Analysis
The versioning system depends on several components working together:
- Models define the schema and constraints that enforce immutability and uniqueness.
- Views orchestrate the re-upload workflow, archiving, replacement, and logging.
- Print preparation services ensure derived artifacts are consistent with the current source.
- Migrations encode the database constraints required for version integrity.
- Retention services handle long-term cleanup of orphaned and expired files.

```mermaid
graph LR
Models["Models<br/>OrderFile, OrderFileVersion"] --> Views["Views<br/>Re-upload flow"]
Views --> Prep["Print Preparation<br/>Source signature checks"]
Views --> Retention["Retention<br/>Cleanup utilities"]
Migrations["Migrations<br/>Uniqueness constraint"] --> Models
Prep --> Models
Retention --> Models
```

**Diagram sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [0004_orderfile_current_version_orderfileversion.py:30-42](file://backend/apps/orders/migrations/0004_orderfile_current_version_orderfileversion.py#L30-L42)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

**Section sources**
- [models.py:284-334](file://backend/apps/orders/models.py#L284-L334)
- [models.py:421-462](file://backend/apps/orders/models.py#L421-L462)
- [views.py:1660-1708](file://backend/apps/orders/views.py#L1660-L1708)
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [0004_orderfile_current_version_orderfileversion.py:30-42](file://backend/apps/orders/migrations/0004_orderfile_current_version_orderfileversion.py#L30-L42)
- [retention.py:31-31](file://backend/apps/orders/services/retention.py#L31-L31)

## Performance Considerations
- Archival writes occur once per re-upload; avoid unnecessary re-uploads to minimize storage churn.
- Derived artifact rebuilds are guarded by source signatures, preventing redundant work when the source has not changed.
- Asynchronous processing can reduce request latency; ensure queues are healthy to avoid backlog.
- Retention cleanup should run periodically to prevent unbounded growth of archived and derived files.

[No sources needed since this section provides general guidance]

## Troubleshooting Guide
Common issues and resolutions:
- Stale final_file after re-upload:
  - Cause: Derived artifact not invalidated.
  - Resolution: Ensure current_version is included in source signatures and rebuild_print_file is called after source changes.
- Duplicate version errors:
  - Cause: Attempting to create two OrderFileVersion rows with the same version_number for one OrderFile.
  - Resolution: Verify version_number assignment logic and rely on the UniqueConstraint to catch conflicts early.
- Orphaned files accumulating:
  - Cause: Deletion scheduling failures or retention jobs not running.
  - Resolution: Confirm delete_storage_names_after_commit is invoked and schedule retention cleanup tasks regularly.
- Resubmission blocked:
  - Cause: No file with current_version greater than 1.
  - Resolution: Require a revised file upload before allowing resubmission.

**Section sources**
- [print_prep.py:202-227](file://backend/apps/orders/services/print_prep.py#L202-L227)
- [0004_orderfile_current_version_orderfileversion.py:30-42](file://backend/apps/orders/migrations/0004_orderfile_current_version_orderfileversion.py#L30-L42)
- [views.py:1742-1755](file://backend/apps/orders/views.py#L1742-L1755)
- [views.py:1803-1817](file://backend/apps/orders/views.py#L1803-L1817)

## Conclusion
The versioning system preserves immutable snapshots of superseded uploads while maintaining a clean, current live file. The current_version field acts as a reliable invalidation key for derived artifacts, ensuring that edited_file and final_file always reflect the latest source. Re-uploads create new versions, clear derived artifacts, and trigger processing or queueing. Cleanup routines remove obsolete files, and migration constraints guarantee version uniqueness. Together, these mechanisms provide a robust, auditable history of file changes suitable for production printing workflows.

[No sources needed since this section summarizes without analyzing specific files]