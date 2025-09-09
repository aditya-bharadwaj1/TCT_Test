"""
Data Access Object for Activity Log operations
Handles all database operations related to activity logging
"""

from datetime import datetime, timezone, timedelta
from typing import List, Dict, Optional, Any
from models import db
from models.activity_log import ActivityLog
from models.user import User
from models.fileupload import FileUpload
from models.activity_log_master import ActivityLogMaster
import logging

logger = logging.getLogger(__name__)


class ActivityLogDAO:
    """DAO for managing activity log records with proper foreign key relationships"""

    def __init__(self):
        """Initialize ActivityLogDAO with database connection"""
        self.db = db
        logger.info("ActivityLogDAO initialized with SQLAlchemy ORM")

    def create_activity_log(
        self,
        user_id: int,
        user_name: str,
        action: str,
        fileuploadid: Optional[int] = None,
        file_name: Optional[str] = None,
        file_path: Optional[str] = None,
        status: Optional[str] = None,
        processing_time: Optional[datetime] = None,
        activity_type_id: Optional[int] = None,
        comments: Optional[str] = None,
    ) -> Optional[int]:
        """
        Create a new activity log entry

        Args:
            user_id: ID of the user performing the activity (foreign key to users.user_id)
            user_name: Name of the user
            action: Description of the action performed
            fileuploadid: Optional file upload ID (foreign key to fileupload.fileuploadid)
            file_name: Optional file name
            file_path: Optional file path
            status: Optional status of the activity
            processing_time: Optional processing time
            activity_type_id: Optional activity type ID (foreign key to activity_log_master.activitylogid)
            comments: Optional comments

        Returns:
            Activity log ID if successful, None otherwise
        """
        try:
            activity_log = ActivityLog(
                user_id=user_id,
                user_name=user_name,
                action=action,
                fileuploadid=fileuploadid,
                file_name=file_name,
                file_path=file_path,
                status=status,
                processing_time=processing_time,
                activity_type_id=activity_type_id,
                comments=comments,
                timestamp=datetime.now(timezone.utc),
            )

            self.db.session.add(activity_log)
            self.db.session.commit()

            logger.info(f"Created activity log entry with ID: {activity_log.log_id}")
            return activity_log.log_id

        except Exception as e:
            self.db.session.rollback()
            logger.error(f"Error creating activity log: {str(e)}")
            return None
    # Add this method to your ActivityLogDAO class in activity_log_dao.py

   # Add this method to your ActivityLogDAO class in activity_log_dao.py

    def get_recent_activities_paginated(
        self,
        tenant_id: int,
        limit: int = 10,
        offset: int = 0,
        max_total: int = 500,
        activity_type_ids: Optional[List[int]] = None,
        status_filter: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Get recent activity logs with pagination, filtered by tenant
        
        Args:
            tenant_id: Tenant ID to filter activities by
            limit: Number of records per page
            offset: Number of records to skip
            max_total: Maximum total records to consider
            activity_type_ids: List of activity type IDs to filter by
            status_filter: Optional status to filter by
            
        Returns:
            Dictionary with activities list and pagination info
        """
        try:
            # Base query with tenant filtering
            base_query = (
                self.db.session.query(ActivityLog)
                .join(User, ActivityLog.user_id == User.user_id)
                .filter(User.tenant_id == tenant_id)
                .options(
                    db.joinedload(ActivityLog.user),
                    db.joinedload(ActivityLog.file_upload),
                    db.joinedload(ActivityLog.activity_type),
                )
            )

            # Apply filters
            if activity_type_ids:
                base_query = base_query.filter(
                    ActivityLog.activity_type_id.in_(activity_type_ids)
                )

            if status_filter:
                base_query = base_query.filter(ActivityLog.status == status_filter)

            # Get total count (limited by max_total) - ENSURE WE ALWAYS HAVE A TOTAL
            total_count_query = base_query.limit(max_total)
            total_count = total_count_query.count()
            
            # Ensure we have at least the current batch size for total_count calculation
            if total_count == 0:
                total_count = len(activity_logs) if activity_logs else 0
            
            # If total_count hits max_total, use max_total as the actual total
            if total_count >= max_total:
                total_count = max_total

            # Get paginated results
            activity_logs = (
                base_query.order_by(ActivityLog.timestamp.desc())
                .limit(limit)
                .offset(offset)
                .all()
            )

            logger.info(f"📊 DAO Query Results: Found {len(activity_logs)} activities, total_count: {total_count}, offset: {offset}, limit: {limit}")

            # Format results
            results = []
            for log in activity_logs:
                # Get module from activity type
                module = 'System'
                if log.activity_type:
                    module = log.activity_type.module if hasattr(log.activity_type, 'module') else 'System'
                
                activity_data = {
                    "log_id": log.log_id,
                    "user_id": log.user_id,
                    "user_name": log.user_name,
                    "user_email": log.user.email if log.user else None,
                    "action": log.action,
                    "fileuploadid": log.fileuploadid,
                    "file_name": log.file_name,
                    "upload_filename": (
                        log.file_upload.uploadfilename if log.file_upload else None
                    ),
                    "status": log.status,
                    "processing_time": (
                        log.processing_time.isoformat()
                        if log.processing_time
                        else None
                    ),
                    "timestamp": (
                        log.timestamp.strftime("%m/%d/%Y %I:%M %p UTC")
                        if log.timestamp 
                        else None
                    ),
                    "timestamp_iso": (
                        log.timestamp.isoformat()
                        if log.timestamp 
                        else None
                    ),
                    "activity_type_id": log.activity_type_id,
                    "activity_type_code": (
                        log.activity_type.code if log.activity_type else None
                    ),
                    "activity_type_description": (
                        log.activity_type.description if log.activity_type else None
                    ),
                    "module": module,
                    "comments": log.comments,
                }
                results.append(activity_data)

            result = {
                "activities": results,
                "total_count": total_count,
                "limit": limit,
                "offset": offset,
                "has_more": offset + limit < total_count,
                "max_total": max_total
            }

            logger.info(f"Retrieved {len(results)} paginated activities for tenant {tenant_id} (total: {total_count})")
            return result

        except Exception as e:
            logger.error(f"Error retrieving paginated activities for tenant {tenant_id}: {str(e)}")
            return {
                "activities": [],
                "total_count": 0,
                "limit": limit,
                "offset": offset,
                "has_more": False,
                "max_total": max_total
            }
    def get_activity_log_by_id(self, log_id: int) -> Optional[Dict]:
        """
        Get activity log by ID with related user and file upload information

        Args:
            log_id: Activity log ID

        Returns:
            Activity log dictionary with relationships or None
        """
        try:
            activity_log = (
                self.db.session.query(ActivityLog)
                .options(
                    db.joinedload(ActivityLog.user),
                    db.joinedload(ActivityLog.file_upload),
                    db.joinedload(ActivityLog.activity_type),
                )
                .filter_by(log_id=log_id)
                .first()
            )

            if not activity_log:
                return None

            return {
                "log_id": activity_log.log_id,
                "user_id": activity_log.user_id,
                "user_name": activity_log.user_name,
                "user_email": activity_log.user.email if activity_log.user else None,
                "action": activity_log.action,
                "fileuploadid": activity_log.fileuploadid,
                "file_name": activity_log.file_name,
                "file_path": activity_log.file_path,
                "upload_filename": (
                    activity_log.file_upload.uploadfilename
                    if activity_log.file_upload
                    else None
                ),
                "status": activity_log.status,
                "processing_time": (
                    activity_log.processing_time.isoformat()
                    if activity_log.processing_time
                    else None
                ),
                "timestamp": (
                    activity_log.timestamp.isoformat()
                    if activity_log.timestamp
                    else None
                ),
                "activity_type_id": activity_log.activity_type_id,
                "activity_type_code": (
                    activity_log.activity_type.code
                    if activity_log.activity_type
                    else None
                ),
                "activity_type_description": (
                    activity_log.activity_type.description
                    if activity_log.activity_type
                    else None
                ),
                "comments": activity_log.comments,
            }

        except Exception as e:
            logger.error(f"Error retrieving activity log by ID: {str(e)}")
            return None

    def get_activity_logs_by_user(
        self,
        user_id: int,
        limit: int = 100,
        offset: int = 0,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
    ) -> List[Dict]:
        """
        Get activity logs for a specific user with related information

        Args:
            user_id: User ID to filter by
            limit: Maximum number of records to return
            offset: Number of records to skip
            start_date: Filter activities after this date
            end_date: Filter activities before this date

        Returns:
            List of activity log dictionaries
        """
        try:
            query = (
                self.db.session.query(ActivityLog)
                .options(
                    db.joinedload(ActivityLog.user),
                    db.joinedload(ActivityLog.file_upload),
                    db.joinedload(ActivityLog.activity_type),
                )
                .filter_by(user_id=user_id)
            )

            if start_date:
                query = query.filter(ActivityLog.timestamp >= start_date)

            if end_date:
                query = query.filter(ActivityLog.timestamp <= end_date)

            activity_logs = (
                query.order_by(ActivityLog.timestamp.desc())
                .limit(limit)
                .offset(offset)
                .all()
            )

            results = []
            for log in activity_logs:
                results.append(
                    {
                        "log_id": log.log_id,
                        "user_id": log.user_id,
                        "user_name": log.user_name,
                        "user_email": log.user.email if log.user else None,
                        "action": log.action,
                        "fileuploadid": log.fileuploadid,
                        "file_name": log.file_name,
                        "upload_filename": (
                            log.file_upload.uploadfilename if log.file_upload else None
                        ),
                        "status": log.status,
                        "processing_time": (
                            log.processing_time.isoformat()
                            if log.processing_time
                            else None
                        ),
                        "timestamp": (
                            log.timestamp.isoformat() if log.timestamp else None
                        ),
                        "activity_type_code": (
                            log.activity_type.code if log.activity_type else None
                        ),
                        "comments": log.comments,
                    }
                )

            logger.info(f"Retrieved {len(results)} activity logs for user {user_id}")
            return results

        except Exception as e:
            logger.error(f"Error retrieving activity logs by user: {str(e)}")
            return []

    def get_activity_logs_by_file_upload(
        self, fileuploadid: int, limit: int = 50
    ) -> List[Dict]:
        """
        Get activity logs for a specific file upload

        Args:
            fileuploadid: File upload ID to filter by
            limit: Maximum number of records to return

        Returns:
            List of activity log dictionaries
        """
        try:
            activity_logs = (
                self.db.session.query(ActivityLog)
                .options(
                    db.joinedload(ActivityLog.user),
                    db.joinedload(ActivityLog.file_upload),
                    db.joinedload(ActivityLog.activity_type),
                )
                .filter_by(fileuploadid=fileuploadid)
                .order_by(ActivityLog.timestamp.desc())
                .limit(limit)
                .all()
            )

            results = []
            for log in activity_logs:
                results.append(
                    {
                        "log_id": log.log_id,
                        "user_id": log.user_id,
                        "user_name": log.user_name,
                        "user_email": log.user.email if log.user else None,
                        "action": log.action,
                        "fileuploadid": log.fileuploadid,
                        "file_name": log.file_name,
                        "upload_filename": (
                            log.file_upload.uploadfilename if log.file_upload else None
                        ),
                        "status": log.status,
                        "processing_time": (
                            log.processing_time.isoformat()
                            if log.processing_time
                            else None
                        ),
                        "timestamp": (
                            log.timestamp.isoformat() if log.timestamp else None
                        ),
                        "activity_type_code": (
                            log.activity_type.code if log.activity_type else None
                        ),
                        "comments": log.comments,
                    }
                )

            logger.info(
                f"Retrieved {len(results)} activity logs for file upload {fileuploadid}"
            )
            return results

        except Exception as e:
            logger.error(f"Error retrieving activity logs by file upload: {str(e)}")
            return []

    def get_recent_activities(
        self,
        limit: int = 100,
        activity_type_ids: Optional[List[int]] = None,
        status_filter: Optional[str] = None,
    ) -> List[Dict]:
        """
        Get recent activity logs with optional filtering

        Args:
            limit: Maximum number of records to return
            activity_type_ids: List of activity type IDs to filter by
            status_filter: Optional status to filter by

        Returns:
            List of activity log dictionaries
        """
        try:
            query = self.db.session.query(ActivityLog).options(
                db.joinedload(ActivityLog.user),
                db.joinedload(ActivityLog.file_upload),
                db.joinedload(ActivityLog.activity_type),
            )

            if activity_type_ids:
                query = query.filter(
                    ActivityLog.activity_type_id.in_(activity_type_ids)
                )

            if status_filter:
                query = query.filter(ActivityLog.status == status_filter)

            activity_logs = (
                query.order_by(ActivityLog.timestamp.desc()).limit(limit).all()
            )

            results = []
            for log in activity_logs:
                results.append(
                    {
                        "log_id": log.log_id,
                        "user_id": log.user_id,
                        "user_name": log.user_name,
                        "user_email": log.user.email if log.user else None,
                        "action": log.action,
                        "fileuploadid": log.fileuploadid,
                        "file_name": log.file_name,
                        "upload_filename": (
                            log.file_upload.uploadfilename if log.file_upload else None
                        ),
                        "status": log.status,
                        "processing_time": (
                            log.processing_time.isoformat()
                            if log.processing_time
                            else None
                        ),
                        "timestamp": (
                            log.timestamp.isoformat() if log.timestamp else None
                        ),
                        "activity_type_code": (
                            log.activity_type.code if log.activity_type else None
                        ),
                        "activity_type_description": (
                            log.activity_type.description if log.activity_type else None
                        ),
                        "comments": log.comments,
                    }
                )

            logger.info(f"Retrieved {len(results)} recent activities")
            return results

        except Exception as e:
            logger.error(f"Error retrieving recent activities: {str(e)}")
            return []

    def update_activity_log_status(
        self,
        log_id: int,
        status: str,
        processing_time: Optional[datetime] = None,
        comments: Optional[str] = None,
    ) -> bool:
        """
        Update the status and processing time of an activity log

        Args:
            log_id: Activity log ID to update
            status: New status
            processing_time: Optional processing completion time
            comments: Optional additional comments

        Returns:
            True if successful, False otherwise
        """
        try:
            activity_log = (
                self.db.session.query(ActivityLog).filter_by(log_id=log_id).first()
            )

            if not activity_log:
                logger.warning(f"Activity log with ID {log_id} not found")
                return False

            activity_log.status = status
            if processing_time:
                activity_log.processing_time = processing_time
            if comments:
                activity_log.comments = comments

            self.db.session.commit()

            logger.info(f"Updated activity log {log_id} status to {status}")
            return True

        except Exception as e:
            self.db.session.rollback()
            logger.error(f"Error updating activity log status: {str(e)}")
            return False

    def get_activity_log_statistics(
        self, start_date: Optional[datetime] = None, end_date: Optional[datetime] = None
    ) -> Dict[str, Any]:
        """
        Get activity log statistics for a given period

        Args:
            start_date: Start date for statistics (optional)
            end_date: End date for statistics (optional)

        Returns:
            Dictionary with statistics
        """
        try:
            query = self.db.session.query(ActivityLog)

            if start_date:
                query = query.filter(ActivityLog.timestamp >= start_date)
            if end_date:
                query = query.filter(ActivityLog.timestamp <= end_date)

            # Total count
            total_activities = query.count()

            # Count by status
            status_counts = (
                query.with_entities(
                    ActivityLog.status, db.func.count(ActivityLog.log_id)
                )
                .group_by(ActivityLog.status)
                .all()
            )

            # Count by activity type
            type_counts = (
                query.join(
                    ActivityLogMaster,
                    ActivityLog.activity_type_id == ActivityLogMaster.activitylogid,
                    isouter=True,
                )
                .with_entities(
                    ActivityLogMaster.code, db.func.count(ActivityLog.log_id)
                )
                .group_by(ActivityLogMaster.code)
                .all()
            )

            # Unique users
            unique_users = query.with_entities(ActivityLog.user_id).distinct().count()

            statistics = {
                "period": {
                    "start_date": start_date.isoformat() if start_date else None,
                    "end_date": end_date.isoformat() if end_date else None,
                },
                "total_activities": total_activities,
                "unique_users": unique_users,
                "by_status": dict(status_counts),
                "by_activity_type": dict(type_counts),
            }

            logger.info(
                f"Generated activity log statistics: {total_activities} total activities"
            )
            return statistics

        except Exception as e:
            logger.error(f"Error generating activity log statistics: {str(e)}")
            return {}

    def delete_old_activity_logs(
        self, days_to_keep: int = 90, batch_size: int = 1000
    ) -> int:
        """
        Delete activity logs older than specified days

        Args:
            days_to_keep: Number of days of logs to keep
            batch_size: Number of records to delete at a time

        Returns:
            Total number of records deleted
        """
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_to_keep)
            total_deleted = 0

            while True:
                # Delete in batches to avoid locking issues
                logs_to_delete = (
                    self.db.session.query(ActivityLog)
                    .filter(ActivityLog.timestamp < cutoff_date)
                    .limit(batch_size)
                    .all()
                )

                if not logs_to_delete:
                    break

                for log in logs_to_delete:
                    self.db.session.delete(log)

                self.db.session.commit()
                deleted_count = len(logs_to_delete)
                total_deleted += deleted_count

                logger.info(f"Deleted batch of {deleted_count} old activity logs")

            logger.info(f"Total activity logs deleted: {total_deleted}")
            return total_deleted

        except Exception as e:
            self.db.session.rollback()
            logger.error(f"Error deleting old activity logs: {str(e)}")
            return 0

    # ====================================================================
    # ADD TO activity_log_dao.py - New method for dashboard recent activities
    # ====================================================================

    def get_recent_activities_for_dashboard(
            self,
            tenant_id: Optional[int] = None,
            limit: int = 10,
            hours_back: int = 24
    ) -> List[Dict]:
        """
        Get recent activities for dashboard display with user-friendly formatting

        Args:
            tenant_id: Optional tenant filter
            limit: Maximum number of records to return (default: 10)
            hours_back: Number of hours to look back (default: 24)

        Returns:
            List of formatted activity log dictionaries for dashboard
        """
        try:
            from datetime import datetime, timezone, timedelta

            # Calculate cutoff time
            cutoff_time = datetime.now(timezone.utc) - timedelta(hours=hours_back)

            # Build query with relationships
            query = (
                self.db.session.query(ActivityLog)
                .options(
                    db.joinedload(ActivityLog.user),
                    db.joinedload(ActivityLog.activity_type)
                )
                .filter(ActivityLog.timestamp >= cutoff_time)
            )

            # Add tenant filter if provided
            if tenant_id:
                query = query.join(User).filter(User.tenant_id == tenant_id)

            # Execute query
            activity_logs = (
                query.order_by(ActivityLog.timestamp.desc())
                .limit(limit)
                .all()
            )

            # Format results for dashboard
            results = []
            for log in activity_logs:
                # Create user-friendly description
                description = log.action
                if log.comments:
                    description += f" - {log.comments}"

                # Determine activity icon/type for frontend
                activity_icon = "user"  # default
                if log.activity_type:
                    if "login" in log.activity_type.code.lower():
                        activity_icon = "login"
                    elif "emp" in log.activity_type.code.lower():
                        activity_icon = "users"
                    elif "spr" in log.activity_type.code.lower():
                        activity_icon = "upload"
                    elif "ev" in log.activity_type.code.lower():
                        activity_icon = "clipboard"
                    elif "file" in log.activity_type.code.lower():
                        activity_icon = "file"
                    elif "qc" in log.activity_type.code.lower():
                        activity_icon = "check"

                # Format timestamp for display
                time_str = log.timestamp.strftime("%m/%d/%Y %I:%M %p UTC") if log.timestamp else ""

                results.append({
                    "id": log.log_id,
                    "description": description,
                    "user_name": log.user_name,
                    "user_email": log.user.email if log.user else None,
                    "timestamp": time_str,
                    "timestamp_iso": log.timestamp.isoformat() if log.timestamp else None,
                    "status": log.status or "SUCCESS",
                    "activity_type": log.activity_type.description if log.activity_type else "System Activity",
                    "activity_icon": activity_icon,
                    "module": log.activity_type.module if log.activity_type else "System"
                })

            logger.info(f"Retrieved {len(results)} recent activities for dashboard")
            return results

        except Exception as e:
            logger.error(f"Error retrieving recent activities for dashboard: {str(e)}")
            return []

    # ====================================================================
    # ADD TO activity_log_dao.py - New method for dashboard activity summary
    # ====================================================================

    def get_dashboard_activity_summary(self, tenant_id: int) -> Dict[str, Any]:
        """
        Get activity summary statistics for dashboard

        Args:
            tenant_id: Tenant ID to filter activities

        Returns:
            Dictionary with activity summary statistics
        """
        try:
            from datetime import datetime, timezone, timedelta

            # Calculate time periods
            now = datetime.now(timezone.utc)
            today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            week_start = today_start - timedelta(days=7)

            # Get activity counts for today
            today_count = self.db.session.query(ActivityLog).join(User).filter(
                User.tenant_id == tenant_id,
                ActivityLog.timestamp >= today_start
            ).count()

            # Get activity counts for this week
            week_count = self.db.session.query(ActivityLog).join(User).filter(
                User.tenant_id == tenant_id,
                ActivityLog.timestamp >= week_start
            ).count()

            # Get unique active users today
            active_users_today = self.db.session.query(ActivityLog.user_id).join(User).filter(
                User.tenant_id == tenant_id,
                ActivityLog.timestamp >= today_start
            ).distinct().count()

            # Get most active module this week
            module_activity = self.db.session.query(
                ActivityLogMaster.module,
                db.func.count(ActivityLog.log_id).label('count')
            ).join(
                ActivityLog, ActivityLog.activity_type_id == ActivityLogMaster.id
            ).join(
                User, ActivityLog.user_id == User.user_id
            ).filter(
                User.tenant_id == tenant_id,
                ActivityLog.timestamp >= week_start
            ).group_by(ActivityLogMaster.module).order_by(db.desc('count')).first()

            most_active_module = module_activity[0] if module_activity else "N/A"

            summary = {
                "activities_today": today_count,
                "activities_this_week": week_count,
                "active_users_today": active_users_today,
                "most_active_module": most_active_module,
                "period": {
                    "today_start": today_start.isoformat(),
                    "week_start": week_start.isoformat()
                }
            }

            logger.info(
                f"Generated dashboard activity summary for tenant {tenant_id}: {today_count} today, {week_count} this week")
            return summary

        except Exception as e:
            logger.error(f"Error generating dashboard activity summary: {str(e)}")
            return {
                "activities_today": 0,
                "activities_this_week": 0,
                "active_users_today": 0,
                "most_active_module": "N/A"
            }