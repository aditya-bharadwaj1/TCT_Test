from dao.activity_log_dao import ActivityLogDAO
from datetime import datetime, timezone
import json
import logging

logger = logging.getLogger(__name__)


class ActivityLogService:
    """
    Service layer for Activity Log operations
    Provides business logic and validation for activity logging
    """

    def __init__(self):
        self.activity_log_dao = ActivityLogDAO()

    def log_user_activity(
        self,
        user_id,
        user_name,
        action,
        status="SUCCESS",
        fileuploadid=None,
        file_name=None,
        file_path=None,
        processing_time=None,
        activity_type_id=None,
        comments=None,
    ):
        """
        Log a user activity with business logic validation

        Args:
            user_id: ID of the user performing the action
            user_name: Username of the user
            action: Description of the action performed
            status: Status of the action (SUCCESS, FAILED, IN_PROGRESS)
            fileuploadid: Optional file upload ID
            file_name: Optional file name
            file_path: Optional file path
            processing_time: Optional processing time in seconds
            activity_type_id: Optional activity type ID
            comments: Optional additional comments

        Returns:
            ActivityLog object if successful
        """
        try:
            logger.info(
                f"Logging activity for user {user_name} (ID: {user_id}): {action}"
            )

            # Validate required fields
            if not user_id or not action:
                raise ValueError("user_id and action are required")

            # Create the activity log
            log_id = self.activity_log_dao.create_activity_log(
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
            )

            logger.info(f"Activity logged successfully with ID: {log_id}")
            return log_id

        except Exception as e:
            logger.error(f"Failed to log activity for user {user_id}: {str(e)}")
            raise Exception(f"Failed to log activity: {str(e)}")

    def log_file_processing(
        self,
        user_id,
        user_name,
        file_upload_id,
        file_name,
        file_path,
        status="IN_PROGRESS",
        processing_time=None,
        activity_type_id=None,
        comments=None,
    ):
        """
        Log file processing activity

        Args:
            user_id: ID of the user processing the file
            user_name: Username of the user
            file_upload_id: ID of the file upload
            file_name: Name of the file being processed
            file_path: Path to the file
            status: Processing status
            processing_time: Time taken for processing
            activity_type_id: Activity type ID
            comments: Additional comments

        Returns:
            ActivityLog object if successful
        """
        action = f"File processing: {file_name}"

        return self.log_user_activity(
            user_id=user_id,
            user_name=user_name,
            action=action,
            status=status,
            fileuploadid=file_upload_id,
            file_name=file_name,
            file_path=file_path,
            processing_time=processing_time,
            activity_type_id=activity_type_id or 5,  # Assuming 5 is file processing
            comments=comments,
        )

    def log_employee_creation(
        self,
        created_by_user_id,
        created_by_username,
        employee_data,
        employee_id,
        user_id,
    ):
        """
        Log employee creation activity

        Args:
            created_by_user_id: ID of user who created the employee
            created_by_username: Username who created the employee
            employee_data: Dictionary with employee information
            employee_id: ID of created employee
            user_id: ID of created user account

        Returns:
            ActivityLog object if successful
        """
        action = f"Created employee: {employee_data.get('first_name', '')} {employee_data.get('last_name', '')}"

        return self.log_user_activity(
            user_id=created_by_user_id,
            user_name=created_by_username,
            action=action,
            status="SUCCESS",
            activity_type_id=1,  # Employee creation
            comments=f"Employee created with role: {employee_data.get('emp_role')} (Employee ID: {employee_id}, User ID: {user_id})",
        )

    # def log_employee_update(
    #     self, updated_by_user_id, updated_by_username, employee_id, update_data
    # ):
    #     """
    #     Log employee update activity
    #
    #     Args:
    #         updated_by_user_id: ID of user who updated the employee
    #         updated_by_username: Username who updated the employee
    #         employee_id: ID of updated employee
    #         update_data: Dictionary with updated fields
    #
    #     Returns:
    #         ActivityLog object if successful
    #     """
    #     action = f"Updated employee profile (ID: {employee_id})"
    #
    #     return self.log_user_activity(
    #         user_id=updated_by_user_id,
    #         user_name=updated_by_username,
    #         action=action,
    #         status="SUCCESS",
    #         activity_type_id=11,  # Employee update
    #         comments=f"Updated fields: {', '.join(update_data.keys())}",
    #     )
    # 4. Updated Activity Log Service (activity_log_service.py)
    def log_employee_update(self, updated_by_user_id, updated_by_username, employee_id, changes_tracked):
        """Log employee update activity with field change tracking in comments"""
        try:
            # Determine activity type and create action description
            activity_type_id, action = self._determine_employee_update_activity(changes_tracked, employee_id)

            # Create comments with only changed fields
            comments = self._create_change_comments(changes_tracked)

            # Use your existing log_user_activity method
            return self.log_user_activity(
                user_id=updated_by_user_id,
                user_name=updated_by_username,
                action=action,
                status="SUCCESS",
                activity_type_id=activity_type_id,
                comments=comments
            )

        except Exception as e:
            logger.error(f"Error logging employee update activity: {str(e)}")
            raise e

    def _determine_employee_update_activity(self, changes_tracked, employee_id):
        """Determine activity type ID and action based on changes - Using Your Exact IDs"""

        # Check for status changes first (highest priority)
        if 'status' in changes_tracked:
            new_status = changes_tracked['status']['new']
            if new_status == 'active':
                return 12, f"Employee activated (ID: {employee_id})"  # EMP003 - ID: 12
            else:
                return 13, f"Employee deactivated (ID: {employee_id})"  # EMP004 - ID: 13

        # Check for role changes
        elif 'emp_role' in changes_tracked:
            return 14, f"Employee role changed (ID: {employee_id})"  # EMP005 - ID: 14

        # General profile update
        else:
            return 11, f"Employee profile updated (ID: {employee_id})"  # EMP002 - ID: 11

    def _create_change_comments(self, changes_tracked):
        """Create comments showing only changed fields"""
        if not changes_tracked:
            return "No changes detected"

        change_details = []
        for field, change in changes_tracked.items():
            old_val = change['old'] if change['old'] is not None else 'None'
            new_val = change['new'] if change['new'] is not None else 'None'
            change_details.append(f"{field}: '{old_val}' → '{new_val}'")

        return f"Fields changed: {', '.join(change_details)}"
    def log_employee_deletion(
        self, deleted_by_user_id, deleted_by_username, employee_id
    ):
        """
        Log employee deletion activity

        Args:
            deleted_by_user_id: ID of user who deleted the employee
            deleted_by_username: Username who deleted the employee
            employee_id: ID of deleted employee

        Returns:
            ActivityLog object if successful
        """
        action = f"Deleted employee (ID: {employee_id})"

        return self.log_user_activity(
            user_id=deleted_by_user_id,
            user_name=deleted_by_username,
            action=action,
            status="SUCCESS",
            activity_type_id=15,  # Employee deletion
            comments=f"Employee {employee_id} deactivated at {datetime.now(timezone.utc).isoformat()}",
        )

    def log_user_login(self, user_id, activity_type_id, username, status, comments):
        """
        Log user login activity

        Args:
            user_id: ID of the user logging in
            username: Username of the user

        Returns:
            ActivityLog object
        """
        action = f"User login"

        return self.log_user_activity(
            user_id=user_id,
            user_name=username,
            action=action,
            status=status,
            fileuploadid=None,
            file_name=None,
            file_path=None,
            processing_time=None,
            activity_type_id=activity_type_id,
            comments=comments,
        )

    def log_register_user(self, user_id, username, status, activity_type_id, comments):
        """
        Log user registration activity

        Args:
            user_id: ID of the user registering
            username: Username of the user

        Returns:
            ActivityLog object
        """
        action = "Employee created"
        return self.log_user_activity(
            user_id=user_id,
            user_name=username,
            action=action,
            status=status,
            fileuploadid=None,
            file_name=None,
            file_path=None,
            processing_time=None,
            activity_type_id=activity_type_id,
            comments=comments,
        )

    def log_declaration_processing(self, user_id, username, email, declaration_token):
        """
        Log declaration processing activity

        Args:
            user_id: ID of user completing declaration
            username: Username completing declaration
            email: Email of user
            declaration_token: Declaration token used

        Returns:
            ActivityLog object if successful
        """
        action = f"Employee declaration completed"

        return self.log_user_activity(
            user_id=user_id,
            user_name=username,
            action=action,
            status="SUCCESS",
            activity_type_id=2,  # Declaration processing
            comments=f"Employee onboarding declaration completed for {email} using token {declaration_token[:8]}...{declaration_token[-8:]}",
        )

    def get_user_activity_history(self, user_id, limit=50, status=None):
        """
        Get activity history for a specific user

        Args:
            user_id: ID of the user
            limit: Maximum number of records to return
            status: Optional status filter

        Returns:
            List of ActivityLog objects
        """
        try:
            logger.info(f"Retrieving activity history for user ID: {user_id}")
            return self.activity_log_dao.get_activity_logs_by_user(
                user_id=user_id, limit=limit
            )
        except Exception as e:
            logger.error(f"Failed to get activity history for user {user_id}: {str(e)}")
            raise Exception(f"Failed to retrieve activity history: {str(e)}")

    def get_recent_activities(self, limit=100, status=None, activity_type_id=None):
        """
        Get recent activities across all users

        Args:
            limit: Maximum number of records to return
            status: Optional status filter
            activity_type_id: Optional activity type filter

        Returns:
            List of ActivityLog objects
        """
        try:
            logger.info(f"Retrieving recent activities (limit: {limit})")
            return self.activity_log_dao.get_recent_activities(limit=limit)
        except Exception as e:
            logger.error(f"Failed to get recent activities: {str(e)}")
            raise Exception(f"Failed to retrieve recent activities: {str(e)}")
    # Add this method to your ActivityLogService class in activity_log_service.py

    def get_recent_activities_paginated(
        self, 
        tenant_id, 
        limit=10, 
        offset=0, 
        max_total=500,
        activity_type_ids=None, 
        status_filter=None
    ):
        """
        Get recent activity logs with pagination for admin dashboard
        
        Args:
            tenant_id: Tenant ID to filter activities
            limit: Number of activities per page (default: 10)
            offset: Starting position (default: 0)
            max_total: Maximum total activities to consider (default: 500)
            activity_type_ids: List of activity type IDs to filter by
            status_filter: Optional status to filter by
            
        Returns:
            Dictionary with activities and pagination info
        """
        try:
            logger.info(f"Getting paginated recent activities for tenant {tenant_id} - limit: {limit}, offset: {offset}")
            
            # Get activities from DAO with pagination
            result = self.activity_log_dao.get_recent_activities_paginated(
                tenant_id=tenant_id,
                limit=limit,
                offset=offset,
                max_total=max_total,
                activity_type_ids=activity_type_ids,
                status_filter=status_filter
            )
            
            logger.info(f"Retrieved {len(result['activities'])} activities out of {result['total_count']} total")
            
            return result
            
        except Exception as e:
            logger.error(f"Failed to get paginated recent activities for tenant {tenant_id}: {str(e)}")
            raise Exception(f"Failed to retrieve paginated recent activities: {str(e)}")
    
    def get_file_processing_activities(self, file_upload_id):
        """
        Get all activities related to a specific file upload

        Args:
            file_upload_id: ID of the file upload

        Returns:
            List of ActivityLog objects
        """
        try:
            logger.info(f"Retrieving activities for file upload ID: {file_upload_id}")
            return self.activity_log_dao.get_activity_logs_by_file_upload(
                file_upload_id
            )
        except Exception as e:
            logger.error(f"Failed to get file processing activities: {str(e)}")
            raise Exception(f"Failed to retrieve file processing activities: {str(e)}")

    def update_activity_status(
        self, activity_log_id, new_status, comments=None, processing_time=None
    ):
        """
        Update the status of an existing activity log

        Args:
            activity_log_id: ID of the activity log to update
            new_status: New status to set
            comments: Optional additional comments
            processing_time: Optional processing time to set

        Returns:
            Updated ActivityLog object
        """
        try:
            logger.info(
                f"Updating activity log {activity_log_id} status to: {new_status}"
            )

            return self.activity_log_dao.update_activity_log_status(
                log_id=activity_log_id,
                status=new_status,
                comments=comments,
                processing_time=processing_time,
            )

        except Exception as e:
            logger.error(f"Failed to update activity status: {str(e)}")
            raise Exception(f"Failed to update activity status: {str(e)}")

    def get_activity_statistics(self, user_id=None, start_date=None, end_date=None):
        """
        Get activity statistics

        Args:
            user_id: Optional user ID filter
            start_date: Optional start date filter
            end_date: Optional end date filter

        Returns:
            Dictionary with statistics
        """
        try:
            logger.info("Retrieving activity statistics")
            return self.activity_log_dao.get_activity_log_statistics(
                user_id=user_id, start_date=start_date, end_date=end_date
            )
        except Exception as e:
            logger.error(f"Failed to get activity statistics: {str(e)}")
            raise Exception(f"Failed to retrieve activity statistics: {str(e)}")

    def cleanup_old_activities(self, days_to_keep=90):
        """
        Clean up old activity logs

        Args:
            days_to_keep: Number of days to keep (default: 90)

        Returns:
            Number of deleted records
        """
        try:
            logger.info(f"Cleaning up activity logs older than {days_to_keep} days")
            deleted_count = self.activity_log_dao.delete_old_activity_logs(days_to_keep)
            logger.info(f"Cleaned up {deleted_count} old activity log records")
            return deleted_count
        except Exception as e:
            logger.error(f"Failed to cleanup old activities: {str(e)}")
            raise Exception(f"Failed to cleanup old activities: {str(e)}")

    # =============================================================================
    # 3. ACTIVITY LOG SERVICE METHODS
    # =============================================================================

    # Add these methods to ActivityLogService (activity_log_service.py)

    def log_insurance_provider_update(self, updated_by_user_id, updated_by_username, provider_id, changes_tracked):
        """Log insurance provider update activity with field change tracking"""
        try:
            # Determine activity type and create action description
            activity_type_id, action = self._determine_insurance_update_activity(changes_tracked, provider_id)

            # Create comments with only changed fields
            comments = self._create_change_comments(changes_tracked)

            # Use existing log_user_activity method
            return self.log_user_activity(
                user_id=updated_by_user_id,
                user_name=updated_by_username,
                action=action,
                status="SUCCESS",
                activity_type_id=activity_type_id,
                comments=comments
            )

        except Exception as e:
            logger.error(f"Error logging insurance provider update activity: {str(e)}")
            raise e

    def log_practice_update(self, updated_by_user_id, updated_by_username, practice_id, changes_tracked):
        """Log practice update activity with field change tracking"""
        try:
            # Determine activity type and create action description
            activity_type_id, action = self._determine_practice_update_activity(changes_tracked, practice_id)

            # Create comments with only changed fields
            comments = self._create_change_comments(changes_tracked)

            # Use existing log_user_activity method
            return self.log_user_activity(
                user_id=updated_by_user_id,
                user_name=updated_by_username,
                action=action,
                status="SUCCESS",
                activity_type_id=activity_type_id,
                comments=comments
            )

        except Exception as e:
            logger.error(f"Error logging practice update activity: {str(e)}")
            raise e

    def _determine_insurance_update_activity(self, changes_tracked, provider_id):
        """Determine insurance provider activity type ID and action based on changes"""

        # Check for status changes first (highest priority)
        if 'IsActive' in changes_tracked:
            new_status = changes_tracked['IsActive']['new']
            if new_status:
                return 23, f"Insurance provider activated (ID: {provider_id})"  # INS003 - ID: 23
            else:
                return 24, f"Insurance provider deactivated (ID: {provider_id})"  # INS004 - ID: 24

        # General profile update
        else:
            return 22, f"Insurance provider profile updated (ID: {provider_id})"  # INS002 - ID: 22

    def _determine_practice_update_activity(self, changes_tracked, practice_id):
        """Determine practice activity type ID and action based on changes"""

        # Check for status changes first (highest priority)
        if 'status' in changes_tracked:
            new_status = changes_tracked['status']['new']
            if new_status == 'Active':
                return 18, f"Practice activated (ID: {practice_id})"  # PRAC003 - ID: 18
            else:
                return 19, f"Practice deactivated (ID: {practice_id})"  # PRAC004 - ID: 19

        # General profile update
        else:
            return 17, f"Practice profile updated (ID: {practice_id})"  # PRAC002 - ID: 17

    def log_declaration_validation_success(self, user_id, username, email, declaration_token):
        """
        Log successful declaration token validation - AUTH007

        Args:
            user_id: ID of user completing declaration
            username: Username completing declaration
            email: Email of user
            declaration_token: Declaration token used

        Returns:
            ActivityLog object if successful
        """
        action = f"Declaration token validation successful"

        return self.log_user_activity(
            user_id=user_id,
            user_name=username,
            action=action,
            status="SUCCESS",
            activity_type_id=7,  # AUTH007 - Declaration token validation successful
            comments=f"Declaration token validated successfully for {email} using token {declaration_token[:8]}...{declaration_token[-8:]}",
        )

    def log_declaration_validation_failed(self, declaration_token, error_reason):
        """
        Log failed declaration token validation - AUTH008

        Args:
            declaration_token: Declaration token that failed
            error_reason: Reason for failure

        Returns:
            ActivityLog object if successful
        """
        action = f"Declaration token validation failed"

        return self.log_user_activity(
            user_id=None,  # No user_id for failed attempts
            user_name="System",  # System user for failed attempts
            action=action,
            status="FAILED",
            activity_type_id=8,  # AUTH008 - Declaration token validation failed
            comments=f"Declaration token validation failed for token {declaration_token[:8]}...{declaration_token[-8:]}. Reason: {error_reason}",
        )

    def log_password_setup_completed(self, user_id, username, email):
        """
        Log successful password setup completion - AUTH009

        Args:
            user_id: ID of user who completed password setup
            username: Username who completed password setup
            email: Email of user

        Returns:
            ActivityLog object if successful
        """
        action = f"Password setup completed"

        return self.log_user_activity(
            user_id=user_id,
            user_name=username,
            action=action,
            status="SUCCESS",
            activity_type_id=9,  # AUTH009 - Password setup completed
            comments=f"Employee onboarding password setup completed for {email}",
        )