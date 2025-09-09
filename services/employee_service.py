# from dao.employee_dao import EmployeeDAO
# from werkzeug.security import generate_password_hash
# from datetime import datetime, timezone, timedelta
# import secrets
# from flask import current_app
# import smtplib
# from email.mime.text import MIMEText
# from email.mime.multipart import MIMEMultipart
# import os

# # Check if email already exists
# from dao.user_dao import UserDAO

# # Find user by declaration token
# from models.user import User
# from models.user import db
# from config.config_loader import load_config
# from models.role import Role

# config = load_config()
# import logging
# from services.assignment_service import AssignmentService

# logger = logging.getLogger(__name__)


# class EmployeeService:
#     VALID_ROLES = [
#         "Night Shift Executive",
#         "Day Shift Executive",
#         "Night Shift Lead",
#         "Day Shift lead",
#         "Quality Control",
#     ]

#     def __init__(self):
#         self.dao = EmployeeDAO()

#     # ====================================================================
#     # UPDATED employee_service.py - Fixed with Single Token and Logging
#     # ====================================================================

#     import logging

#     logger = logging.getLogger(__name__)

#     def create_employee(self, employee_data, created_by_user):
#         """
#         Create employee with user account, declaration link, and practice assignments for Day Shift lead
#         """
#         logger.info("=== Employee creation process started ===")
#         logger.info(
#             f"Creating employee for email: {employee_data.get('email')}, username: {employee_data.get('username')}"
#         )
#         logger.info(
#             f"Employee role: {employee_data.get('emp_role')}, created by user: {created_by_user.username}"
#         )

#         # Validate role
#         if employee_data["emp_role"] not in self.VALID_ROLES:
#             logger.error(f"Invalid employee role provided: {employee_data['emp_role']}")
#             raise ValueError(
#                 f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
#             )

#         # Validate required fields
#         required_fields = [
#             "username",
#             "email",
#             "first_name",
#             "last_name",
#             "emp_role",
#             "password",
#         ]
#         for field in required_fields:
#             if not employee_data.get(field):
#                 logger.error(f"Missing required field: {field}")
#                 raise ValueError(f"Field '{field}' is required")

#         # Validate practice selection for Day Shift lead
#         practice_ids = employee_data.get("practice_ids", [])
#         if employee_data["emp_role"] == "Day Shift lead" and not practice_ids:
#             logger.warning(f"Day Shift lead created without practice assignments")

#         logger.info("All required fields validated successfully")

#         # Check if email already exists
#         from dao.user_dao import UserDAO

#         user_dao = UserDAO()
#         if user_dao.get_by_email(employee_data["email"]):
#             logger.warning(
#                 f"Employee creation failed: Email already exists - {employee_data['email']}"
#             )
#             raise ValueError("Email already exists")

#         logger.info("Email availability check passed")

#         # Generate declaration token
#         import secrets

#         declaration_token = secrets.token_urlsafe(32)
#         logger.info(
#             f"Generated declaration token: {declaration_token[:8]}...{declaration_token[-8:]}"
#         )

#         from models.role import Role

#         role = Role.query.filter_by(role_name=employee_data["emp_role"]).first()
#         if not role:
#             raise ValueError(f"Role '{employee_data['emp_role']}' not found.")

#         # Prepare user data
#         from werkzeug.security import generate_password_hash

#         user_data = {
#             "username": employee_data["username"],
#             "email": employee_data["email"],
#             "password_hash": generate_password_hash(employee_data["password"]),
#             "tenant_id": created_by_user.tenant_id,
#             "first_name": employee_data["first_name"],
#             "last_name": employee_data["last_name"],
#             "role_id": role.role_id,
#         }
#         logger.info(f"User data prepared for tenant: {created_by_user.tenant_id}")

#         # Prepare employee data
#         emp_data = {
#             "tenant_id": created_by_user.tenant_id,
#             "username": employee_data["username"],
#             "role_id": role.role_id,
#             "country_code": employee_data.get("country_code", "+1"),
#             "phone_num": employee_data.get("phone_num"),
#         }
#         logger.info("Employee data prepared")

#         # Generate declaration link
#         declaration_link = self._generate_declaration_link(
#             declaration_token, employee_data["email"]
#         )
#         logger.info(f"Declaration link generated: {declaration_link}")

#         # Prepare link data
#         from datetime import datetime, timezone, timedelta

#         link_data = {
#             "link": declaration_link,
#             "code": declaration_token,
#             "valid_until": datetime.now(timezone.utc) + timedelta(days=7),
#         }
#         logger.info(f"Link data prepared with expiry: {link_data['valid_until']}")

#         # Handle employee creation and practice assignments in separate transactions
#         result = None
#         assignment_result = {"rules_created": 0, "rules": []}

#         try:
#             logger.info("Starting employee creation transaction...")

#             # Create employee, user, and link first
#             result = self.dao.create_employee_with_user_transaction(
#                 user_data,
#                 emp_data,
#                 link_data,
#                 created_by_user.user_id,
#                 declaration_token,
#             )

#             logger.info(f"Employee creation transaction completed successfully")
#             logger.info(
#                 f"Created user ID: {result['user'].user_id}, employee ID: {result['employee'].emp_id}"
#             )

#             # Handle practice assignments in a separate transaction AFTER employee creation is committed
#             if employee_data["emp_role"] == "Day Shift lead" and practice_ids:
#                 logger.info(
#                     f"Starting practice assignment transaction for Day Shift lead: {practice_ids}"
#                 )

#                 try:
#                     assignment_service = AssignmentService()

#                     # This will handle its own transaction
#                     assignment_result = (
#                         assignment_service.create_day_shift_lead_practice_assignments(
#                             emp_id=result["employee"].emp_id,
#                             tenant_id=created_by_user.tenant_id,
#                             practice_ids=practice_ids,
#                             created_by_user_id=created_by_user.user_id,
#                         )
#                     )

#                     logger.info(
#                         f"Practice assignments created: {assignment_result['rules_created']} rules"
#                     )

#                 except Exception as assignment_error:
#                     logger.error(f"Practice assignment failed: {str(assignment_error)}")
#                     # Don't fail the entire employee creation if practice assignment fails
#                     logger.warning(
#                         "Employee was created successfully, but practice assignment failed"
#                     )
#                     assignment_result = {
#                         "rules_created": 0,
#                         "rules": [],
#                         "error": str(assignment_error),
#                         "success": False,
#                     }

#             # Send declaration email
#             logger.info(f"Sending declaration email to: {employee_data['email']}")
#             try:
#                 self._send_declaration_email(
#                     employee_data["email"],
#                     employee_data["first_name"],
#                     declaration_link,
#                 )
#                 logger.info("Declaration email sent successfully")
#             except Exception as email_error:
#                 logger.warning(f"Declaration email failed: {str(email_error)}")
#                 # Don't fail the entire process for email issues

#             logger.info("=== Employee creation process completed successfully ===")

#             # Prepare success message based on what actually happened
#             practice_message = ""
#             if employee_data["emp_role"] == "Day Shift lead":
#                 if assignment_result.get("success", True):
#                     practice_message = f" {assignment_result['rules_created']} practice assignment rules created."
#                 else:
#                     practice_message = f" Practice assignment failed: {assignment_result.get('error', 'Unknown error')}."

#             return {
#                 "employee": result["employee"],
#                 "user": result["user"],
#                 "declaration_link": declaration_link,
#                 "declaration_token": declaration_token,
#                 "practice_assignments": assignment_result,
#                 "message": f"Employee created successfully and declaration email sent.{practice_message}",
#             }

#         except Exception as e:
#             logger.error(f"Employee creation failed: {str(e)}")
#             logger.error(f"Exception type: {type(e).__name__}")
#             import traceback

#             logger.error(f"Stack trace: {traceback.format_exc()}")

#             # Ensure proper cleanup
#             try:
#                 from models import db

#                 db.session.rollback()
#             except:
#                 pass

#             raise Exception(f"Failed to create employee: {str(e)}")

#     def update_employee(self, emp_id, update_data, updated_by_user):
#         """Update employee with practice assignment changes for Day Shift lead"""
#         # Validate role if provided
#         if (
#             "emp_role" in update_data
#             and update_data["emp_role"] not in self.VALID_ROLES
#         ):
#             raise ValueError(
#                 f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
#             )

#         # Separate employee and user data
#         employee_fields = ["emp_role", "is_active"]
#         user_fields = ["username", "email", "first_name", "last_name", "user_role"]

#         employee_data = {k: v for k, v in update_data.items() if k in employee_fields}
#         user_data = {k: v for k, v in update_data.items() if k in user_fields}

#         # Extract practice assignments
#         practice_ids = update_data.get("practice_ids", [])

#         # Handle employee update and practice assignments separately
#         try:
#             # Call DAO with change tracking
#             employee, changes_tracked = self.dao.update_employee(
#                 emp_id, employee_data, user_data, updated_by_user.user_id
#             )

#             if not employee:
#                 return None, None, {"rules_added": 0, "rules_deactivated": 0}

#             # Handle practice assignments for Day Shift lead
#             assignment_result = {"rules_added": 0, "rules_deactivated": 0}
#             current_role = update_data.get("emp_role")

#             # Get current employee role if not in update data
#             if not current_role:
#                 from models.role import Role

#                 current_employee = self.dao.get_employee_by_id(emp_id)
#                 if current_employee and current_employee.role:
#                     current_role = current_employee.role.role_name

#             if current_role == "Day Shift lead":
#                 logger.info(
#                     f"Updating practice assignments for Day Shift lead: {practice_ids}"
#                 )

#                 try:
#                     assignment_service = AssignmentService()
#                     assignment_result = (
#                         assignment_service.update_day_shift_lead_practice_assignments(
#                             emp_id=emp_id,
#                             tenant_id=updated_by_user.tenant_id,
#                             new_practice_ids=practice_ids,
#                             updated_by_user_id=updated_by_user.user_id,
#                         )
#                     )

#                     logger.info(
#                         f"Practice assignments updated: {assignment_result['rules_added']} added, {assignment_result['rules_deactivated']} deactivated"
#                     )

#                 except Exception as assignment_error:
#                     logger.error(
#                         f"Practice assignment update failed: {str(assignment_error)}"
#                     )
#                     # Don't fail the entire update if practice assignment fails
#                     assignment_result = {
#                         "rules_added": 0,
#                         "rules_deactivated": 0,
#                         "error": str(assignment_error),
#                     }

#             return employee, changes_tracked, assignment_result

#         except Exception as e:
#             logger.error(f"Employee update failed: {str(e)}")
#             try:
#                 from models import db

#                 db.session.rollback()
#             except:
#                 pass
#             raise Exception(f"Failed to update employee: {str(e)}")

#     def get_employee(self, emp_id):
#         """Get employee by ID"""
#         return self.dao.get_employee_by_id(emp_id)

#     def get_all_employees(self, tenant_id=None):
#         """Get all employees"""
#         return self.dao.get_all_employees(tenant_id)

#     # def update_employee(self, emp_id, update_data, updated_by_user):
#     #     """Update employee"""
#     #     # Validate role if provided
#     #     if 'emp_role' in update_data and update_data['emp_role'] not in self.VALID_ROLES:
#     #         raise ValueError(f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}")

#     #     # Separate employee and user data
#     #     employee_fields = ['emp_role', 'is_active']
#     #     user_fields = ['username', 'email', 'first_name', 'last_name', 'user_role']

#     #     employee_data = {k: v for k, v in update_data.items() if k in employee_fields}
#     #     user_data = {k: v for k, v in update_data.items() if k in user_fields}
#     #     # Call DAO with change tracking
#     #     employee, changes_tracked = self.dao.update_employee(emp_id, employee_data, user_data, updated_by_user.user_id)

#     #     return employee, changes_tracked

#     def delete_employee(self, emp_id, deleted_by_user):
#         """Delete (deactivate) employee"""
#         return self.dao.delete_employee(emp_id, deleted_by_user.user_id)

#     def get_employees_by_role(self, emp_role, tenant_id=None):
#         """Get employees by role"""
#         if emp_role not in self.VALID_ROLES:
#             raise ValueError(
#                 f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
#             )

#         return self.dao.get_employees_by_role(emp_role, tenant_id)

#     def process_declaration(self, declaration_token, declaration_data):
#         """Process employee declaration"""
#         try:
#             logger.info("=== Declaration processing started ===")
#             logger.info(
#                 f"Processing declaration for token: {declaration_token[:8]}...{declaration_token[-8:]}"
#             )

#             # Find user by declaration token
#             user = User.query.filter_by(declaration_token=declaration_token).first()

#             if not user:
#                 logger.warning(
#                     f"Declaration failed: Invalid token provided - {declaration_token[:8]}..."
#                 )
#                 raise ValueError("Invalid declaration token")

#             logger.info(
#                 f"User found for declaration: {user.username} (ID: {user.user_id})"
#             )

#             # Update user declaration status
#             user.is_declared = True
#             logger.info("User declaration status updated to True")

#             # Update link status to USED
#             logger.info("Updating link status to USED...")
#             self.dao.update_link_status(declaration_token, "USED", user.user_id)

#             # Commit changes
#             db.session.commit()
#             logger.info("Declaration changes committed to database")

#             logger.info("=== Declaration processing completed successfully ===")
#             return {"message": "Declaration processed successfully"}

#         except Exception as e:
#             logger.error(f"Declaration processing failed: {str(e)}")
#             logger.error(f"Exception type: {type(e).__name__}")
#             import traceback

#             logger.error(f"Stack trace: {traceback.format_exc()}")
#             raise Exception(f"Failed to process declaration: {str(e)}")

#     def _generate_declaration_link(self, declaration_token, email):
#         """Generate declaration link"""
#         try:
#             frontend_url = current_app.config.get("FLASK", {}).get(
#                 "FRONTEND_URL", "http://localhost:8080"
#             )
#             link = (
#                 f"{frontend_url}/employee-declaration/{declaration_token}?email={email}"
#             )
#             logger.info(f"Generated declaration link with frontend URL: {frontend_url}")
#             return link
#         except Exception as e:
#             logger.error(f"Failed to generate declaration link: {str(e)}")
#             # Fallback to default URL
#             link = f"http://localhost:8080/employee-declaration/{declaration_token}?email={email}"
#             logger.warning(f"Using fallback declaration link: {link}")
#             return link

#     def _send_declaration_email(self, email, first_name, declaration_link):
#         """Send declaration email to employee"""
#         try:
#             # ✅ FIXED: Load config properly

#             # Create email content
#             subject = "Employee Declaration Required - Dental Insurance Portal"

#             html_body = f"""
#             <html>
#             <body style="font-family: Arial, sans-serif;">
#                 <h2>Employee Declaration Required</h2>
#                 <p>Dear {first_name},</p>
#                 <p>Welcome to the Dental Insurance Portal! Your employee account has been created successfully.</p>
#                 <p>To complete your onboarding process, please complete your employee declaration by clicking the link below:</p>
#                 <p><a href="{declaration_link}" style="background-color: #4CAF50; color: white; padding: 10px 20px; text-decoration: none; border-radius: 5px;">Complete Declaration</a></p>
#                 <p>This link will expire in 7 days.</p>
#                 <p>If you have any questions, please contact your administrator.</p>
#                 <p>Best regards,<br>Dental Insurance Team</p>
#             </body>
#             </html>
#             """

#             # ✅ FIXED: Access email config correctly
#             email_config = config["EMAIL"]

#             # Create email message
#             msg = MIMEMultipart("alternative")
#             msg["Subject"] = subject
#             msg["From"] = email_config["MAIL_DEFAULT_SENDER"]
#             msg["To"] = email

#             html_part = MIMEText(html_body, "html")
#             msg.attach(html_part)

#             # ✅ ENABLE ACTUAL EMAIL SENDING
#             smtp_server = smtplib.SMTP(
#                 email_config["MAIL_SERVER"], email_config["MAIL_PORT"]
#             )
#             smtp_server.starttls()
#             smtp_server.login(
#                 email_config["MAIL_USERNAME"], email_config["MAIL_PASSWORD"]
#             )
#             smtp_server.send_message(msg)
#             smtp_server.quit()

#             print(f"✅ Declaration email sent successfully to: {email}")
#             print(f"Declaration link: {declaration_link}")

#         except Exception as e:
#             print(f"❌ Failed to send declaration email: {str(e)}")
#             # Don't raise exception for email failure - employee is still created

#     # Add these methods to the EmployeeService class in employee_service.py
#     def process_employee_declaration(self, declaration_token, data):
#         """
#         Process employee declaration with password setup
#         Business logic layer - validates input and coordinates operations
#         """
#         try:
#             logger.info(
#                 f"Service: Starting processing for token: {declaration_token[:8]}..."
#             )

#             new_password = data.get("password")
#             confirm_password = data.get("confirm_password")
#             logger.info(f"Validating passwords for token: {declaration_token[:8]}...")

#             self._validate_declaration_input(new_password, confirm_password)
#             logger.info(
#                 f"Password validation passed for token: {declaration_token[:8]}"
#             )

#             user_info = self.dao.get_user_and_link_by_token(declaration_token)
#             logger.info(
#                 f"Retrieved user and link info for token: {declaration_token[:8]}"
#             )

#             if not user_info:
#                 logger.warning(f"No user/link found for token: {declaration_token[:8]}")
#                 raise ValueError("Invalid declaration token")

#             user, link = user_info["user"], user_info["link"]

#             self._validate_link_status(link)
#             logger.info(f"Link status validated for token: {declaration_token[:8]}")

#             password_hash = generate_password_hash(new_password)
#             logger.info(f"Password hashed for user ID: {user.user_id}")

#             self.dao.update_user_declaration(
#                 user.user_id, password_hash, declaration_token
#             )
#             logger.info(f"User and link updated in DB for user ID: {user.user_id}")

#             redirect_url = config.get("FLASK", {}).get("FRONTEND_LOGIN_URL", "/login")
#             logger.info(f"Redirect URL fetched: {redirect_url}")

#             logger.info(
#                 f"Declaration completed successfully for user: {user.username} (ID: {user.user_id})"
#             )

#             return {
#                 "message": "Declaration completed successfully. You can now login with your new password.",
#                 "redirect_url": redirect_url,
#             }

#         except ValueError:
#             raise
#         except Exception as e:
#             logger.error(
#                 f"Service: Failed to process declaration for token {declaration_token[:8]}...: {str(e)}"
#             )
#             raise Exception(f"Failed to process declaration: {str(e)}")

#     def _validate_declaration_input(self, password, confirm_password):
#         """
#         Validate declaration input data
#         Private method for business logic validation
#         """
#         if not password or not confirm_password:
#             raise ValueError("Password and confirm password are required")

#         if password != confirm_password:
#             raise ValueError("Passwords do not match")

#         if len(password.strip()) == 0:
#             raise ValueError("Password cannot be empty")

#     def _validate_link_status(self, link):
#         """
#         Validate link status and expiry
#         Private method for business logic validation
#         """
#         from datetime import datetime, timezone

#         if link.status == "USED":
#             raise ValueError("Declaration link has already been used")

#         if link.valid_until < datetime.now(timezone.utc):
#             # Mark link as expired in database
#             self.dao.update_link_status(link.code, "EXPIRED")
#             raise ValueError("Declaration link has expired")

from dao.employee_dao import EmployeeDAO
from werkzeug.security import generate_password_hash
from datetime import datetime, timezone, timedelta
import secrets
from flask import current_app
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import os

# Check if email already exists
from dao.user_dao import UserDAO

# Find user by declaration token
from models.user import User
from models.user import db
from config.config_loader import load_config
from models.role import Role
import traceback

config = load_config()
import logging
from services.assignment_service import AssignmentService

logger = logging.getLogger(__name__)


class EmployeeService:
    VALID_ROLES = [
        "Night Shift Executive",
        "Day Shift Executive",
        "Night Shift Lead",
        "Day Shift lead",
        "Quality Control",
    ]

    def __init__(self):
        self.dao = EmployeeDAO()
        self.config = load_config()

    # ====================================================================
    # UPDATED employee_service.py - Fixed with Single Token and Logging
    # ====================================================================

    import logging

    logger = logging.getLogger(__name__)

    def create_employee(self, employee_data, created_by_user):
        """
        Create employee with user account, declaration link, and practice assignments for Day Shift lead
        """
        logger.info("=== Employee creation process started ===")
        logger.info(
            f"Creating employee for email: {employee_data.get('email')}, username: {employee_data.get('username')}"
        )
        logger.info(
            f"Employee role: {employee_data.get('emp_role')}, created by user: {created_by_user.username}"
        )

        # Validate role
        if employee_data["emp_role"] not in self.VALID_ROLES:
            logger.error(f"Invalid employee role provided: {employee_data['emp_role']}")
            raise ValueError(
                f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
            )

        # Validate required fields
        required_fields = [
            "username",
            "email",
            "first_name",
            "last_name",
            "emp_role",
            "password",
        ]
        for field in required_fields:
            if not employee_data.get(field):
                logger.error(f"Missing required field: {field}")
                raise ValueError(f"Field '{field}' is required")

        # Validate practice selection for Day Shift lead
        practice_ids = employee_data.get("practice_ids", [])
        if employee_data["emp_role"] == "Day Shift lead" and not practice_ids:
            logger.warning("Day Shift lead created without practice assignments")

        logger.info("All required fields validated successfully")

        # Check if email already exists
        user_dao = UserDAO()
        if user_dao.get_by_email(employee_data["email"]):
            logger.warning(
                f"Employee creation failed: Email already exists - {employee_data['email']}"
            )
            raise ValueError("Email already exists")

        logger.info("Email availability check passed")

        # Generate declaration token

        declaration_token = secrets.token_urlsafe(32)
        logger.info(
            f"Generated declaration token: {declaration_token[:8]}...{declaration_token[-8:]}"
        )

        role = Role.query.filter_by(role_name=employee_data["emp_role"]).first()
        if not role:
            raise ValueError(f"Role '{employee_data['emp_role']}' not found.")

        # Prepare user data
        from werkzeug.security import generate_password_hash

        user_data = {
            "username": employee_data["username"],
            "email": employee_data["email"],
            "password_hash": generate_password_hash(employee_data["password"]),
            "tenant_id": created_by_user.tenant_id,
            "first_name": employee_data["first_name"],
            "last_name": employee_data["last_name"],
            "role_id": role.role_id,
        }
        logger.info(f"User data prepared for tenant: {created_by_user.tenant_id}")

        # Prepare employee data
        emp_data = {
            "tenant_id": created_by_user.tenant_id,
            "username": employee_data["username"],
            "role_id": role.role_id,
            "country_code": employee_data.get("country_code", "+1"),
            "phone_num": employee_data.get("phone_num"),
        }
        logger.info("Employee data prepared")

        # Generate declaration link
        declaration_link = self._generate_declaration_link(
            declaration_token, employee_data["email"]
        )
        logger.info(f"Declaration link generated: {declaration_link}")

        # Prepare link data
        link_data = {
            "link": declaration_link,
            "code": declaration_token,
            "valid_until": datetime.now(timezone.utc) + timedelta(days=7),
        }
        logger.info(f"Link data prepared with expiry: {link_data['valid_until']}")

        # Handle employee creation and practice assignments in separate transactions
        result = None
        assignment_result = {"rules_created": 0, "rules": []}

        try:
            logger.info("Starting employee creation transaction...")

            # Create employee, user, and link first
            result = self.dao.create_employee_with_user_transaction(
                user_data,
                emp_data,
                link_data,
                created_by_user.user_id,
                declaration_token,
            )

            logger.info("Employee creation transaction completed successfully")
            logger.info(
                f"Created user ID: {result['user'].user_id}, employee ID: {result['employee'].emp_id}"
            )

            # Handle practice assignments in a separate transaction AFTER employee creation is committed
            if employee_data["emp_role"] == "Day Shift lead" and practice_ids:
                logger.info(
                    f"Starting practice assignment transaction for Day Shift lead: {practice_ids}"
                )

                try:
                    assignment_service = AssignmentService()

                    # This will handle its own transaction
                    assignment_result = (
                        assignment_service.create_day_shift_lead_practice_assignments(
                            emp_id=result["employee"].emp_id,
                            tenant_id=created_by_user.tenant_id,
                            practice_ids=practice_ids,
                            created_by_user_id=created_by_user.user_id,
                        )
                    )

                    logger.info(
                        f"Practice assignments created: {assignment_result['rules_created']} rules"
                    )

                except Exception as assignment_error:
                    logger.error(f"Practice assignment failed: {str(assignment_error)}")
                    # Don't fail the entire employee creation if practice assignment fails
                    logger.warning(
                        "Employee was created successfully, but practice assignment failed"
                    )
                    assignment_result = {
                        "rules_created": 0,
                        "rules": [],
                        "error": str(assignment_error),
                        "success": False,
                    }

            # Send declaration email
            logger.info(f"Sending declaration email to: {employee_data['email']}")
            try:
                self._send_declaration_email(
                    employee_data["email"],
                    employee_data["first_name"],
                    declaration_link,
                )
                logger.info("Declaration email sent successfully")
            except Exception as email_error:
                logger.warning(f"Declaration email failed: {str(email_error)}")
                # Don't fail the entire process for email issues

            logger.info("=== Employee creation process completed successfully ===")

            # Prepare success message based on what actually happened
            practice_message = ""
            if employee_data["emp_role"] == "Day Shift lead":
                if assignment_result.get("success", True):
                    practice_message = f" {assignment_result['rules_created']} practice assignment rules created."
                else:
                    practice_message = f" Practice assignment failed: {assignment_result.get('error', 'Unknown error')}."

            return {
                "employee": result["employee"],
                "user": result["user"],
                "declaration_link": declaration_link,
                "declaration_token": declaration_token,
                "practice_assignments": assignment_result,
                "message": f"Employee created successfully and declaration email sent.{practice_message}",
            }

        except Exception as e:
            logger.error(f"Employee creation failed: {str(e)}")
            logger.error(f"Exception type: {type(e).__name__}")
            import traceback

            logger.error(f"Stack trace: {traceback.format_exc()}")

            # Ensure proper cleanup
            try:
                from models import db

                db.session.rollback()
            except Exception:
                pass

            raise Exception(f"Failed to create employee: {str(e)}")

    def update_employee(self, emp_id, update_data, updated_by_user):
        """Update employee with practice assignment changes for Day Shift lead"""
        # Validate role if provided
        if (
            "emp_role" in update_data
            and update_data["emp_role"] not in self.VALID_ROLES
        ):
            raise ValueError(
                f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
            )

        # Separate employee and user data
        employee_fields = ["emp_role", "is_active"]
        user_fields = ["username", "email", "first_name", "last_name", "user_role"]

        employee_data = {k: v for k, v in update_data.items() if k in employee_fields}
        user_data = {k: v for k, v in update_data.items() if k in user_fields}

        # Extract practice assignments
        practice_ids = update_data.get("practice_ids", [])

        # Handle employee update and practice assignments separately
        try:
            # Call DAO with change tracking
            employee, changes_tracked = self.dao.update_employee(
                emp_id, employee_data, user_data, updated_by_user.user_id
            )

            if not employee:
                return None, None, {"rules_added": 0, "rules_deactivated": 0}

            # Handle practice assignments for Day Shift lead
            assignment_result = {"rules_added": 0, "rules_deactivated": 0}
            current_role = update_data.get("emp_role")

            # Get current employee role if not in update data
            if not current_role:
                from models.role import Role

                current_employee = self.dao.get_employee_by_id(emp_id)
                if current_employee and current_employee.role:
                    current_role = current_employee.role.role_name

            if current_role == "Day Shift lead":
                logger.info(
                    f"Updating practice assignments for Day Shift lead: {practice_ids}"
                )

                try:
                    assignment_service = AssignmentService()
                    assignment_result = (
                        assignment_service.update_day_shift_lead_practice_assignments(
                            emp_id=emp_id,
                            tenant_id=updated_by_user.tenant_id,
                            new_practice_ids=practice_ids,
                            updated_by_user_id=updated_by_user.user_id,
                        )
                    )

                    logger.info(
                        f"Practice assignments updated: {assignment_result['rules_added']} added, {assignment_result['rules_deactivated']} deactivated"
                    )

                except Exception as assignment_error:
                    logger.error(
                        f"Practice assignment update failed: {str(assignment_error)}"
                    )
                    # Don't fail the entire update if practice assignment fails
                    assignment_result = {
                        "rules_added": 0,
                        "rules_deactivated": 0,
                        "error": str(assignment_error),
                    }

            return employee, changes_tracked, assignment_result

        except Exception as e:
            logger.error(f"Employee update failed: {str(e)}")
            try:
                from models import db

                db.session.rollback()
            except Exception:
                pass
            raise Exception(f"Failed to update employee: {str(e)}")

    def get_employee(self, emp_id):
        """Get employee by ID"""
        return self.dao.get_employee_by_id(emp_id)

    def get_all_employees(self, tenant_id=None):
        """Get all employees"""
        return self.dao.get_all_employees(tenant_id)

    def delete_employee(self, emp_id, deleted_by_user):
        """Delete (deactivate) employee"""
        return self.dao.delete_employee(emp_id, deleted_by_user.user_id)

    def get_employees_by_role(self, emp_role, tenant_id=None):
        """Get employees by role"""
        if emp_role not in self.VALID_ROLES:
            raise ValueError(
                f"Invalid employee role. Must be one of: {', '.join(self.VALID_ROLES)}"
            )

        return self.dao.get_employees_by_role(emp_role, tenant_id)

    def process_declaration(self, declaration_token, declaration_data):
        """Process employee declaration"""
        try:
            logger.info("=== Declaration processing started ===")
            logger.info(
                f"Processing declaration for token: {declaration_token[:8]}...{declaration_token[-8:]}"
            )

            # Find user by declaration token
            user = User.query.filter_by(declaration_token=declaration_token).first()

            if not user:
                logger.warning(
                    f"Declaration failed: Invalid token provided - {declaration_token[:8]}..."
                )
                raise ValueError("Invalid declaration token")

            logger.info(
                f"User found for declaration: {user.username} (ID: {user.user_id})"
            )

            # Update user declaration status
            user.is_declared = True
            logger.info("User declaration status updated to True")

            # Update link status to USED
            logger.info("Updating link status to USED...")
            self.dao.update_link_status(declaration_token, "USED", user.user_id)

            # Commit changes
            db.session.commit()
            logger.info("Declaration changes committed to database")

            logger.info("=== Declaration processing completed successfully ===")
            return {"message": "Declaration processed successfully"}

        except Exception as e:
            logger.error(f"Declaration processing failed: {str(e)}")
            logger.error(f"Exception type: {type(e).__name__}")
            logger.error(f"Stack trace: {traceback.format_exc()}")
            raise Exception(f"Failed to process declaration: {str(e)}")

    def _generate_declaration_link(self, declaration_token, email):
        """Generate declaration link"""
        try:
            frontend_url = config.get("FLASK", {}).get(
                "FRONTEND_URL", "http://93.127.172.232"
            )
            link = (
                f"{frontend_url}/employee-declaration/{declaration_token}?email={email}"
            )
            logger.info(f"Generated declaration link with frontend URL: {frontend_url}")
            return link
        except Exception as e:
            logger.error(f"Failed to generate declaration link: {str(e)}")
            # Fallback to default URL
            link = f"http://93.127.172.232/employee-declaration/{declaration_token}?email={email}"
            logger.warning(f"Using fallback declaration link: {link}")
            return link

    def _send_declaration_email(self, email, first_name, declaration_link):
        """Send declaration email to employee"""
        try:
            # ✅ FIXED: Load config properly

            # Create email content
            subject = "Employee Activation Required - Dental Insurance Portal"

            html_body = f"""
<html>
  <body style="font-family: Arial, sans-serif;">
    <h2>Employee Activation Required</h2>
    <p>Dear {first_name},</p>
    <p>Welcome to the Dental Insurance Portal! Your employee account has been created successfully.</p>
    <p>To complete your onboarding process, please complete your employee activation by clicking the link below:</p>
    
    <div style="text-align: center; margin: 20px 0;">
      <a href="{declaration_link}" 
         style="background-color: #4CAF50; color: white; padding: 10px 20px; 
                text-decoration: none; border-radius: 5px; display: inline-block;">
        Complete Activation
      </a>
    </div>
    
    <div style="text-align: center;">
      <p>This link will expire in 7 days.</p>
    </div>
    <p>If you have any questions, please contact your administrator.</p>
    <p>Best regards,<br>Dental Insurance Team</p>
  </body>
</html>
            """

            # ✅ FIXED: Access email config correctly
            email_config = config["EMAIL"]

            # Create email message
            msg = MIMEMultipart("alternative")
            msg["Subject"] = subject
            msg["From"] = email_config["MAIL_DEFAULT_SENDER"]
            msg["To"] = email

            html_part = MIMEText(html_body, "html")
            msg.attach(html_part)

            # ✅ ENABLE ACTUAL EMAIL SENDING
            smtp_server = smtplib.SMTP(
                email_config["MAIL_SERVER"], email_config["MAIL_PORT"]
            )
            smtp_server.starttls()
            smtp_server.login(
                email_config["MAIL_USERNAME"], email_config["MAIL_PASSWORD"]
            )
            smtp_server.send_message(msg)
            smtp_server.quit()

            print(f"✅ Declaration email sent successfully to: {email}")
            print(f"Declaration link: {declaration_link}")

        except Exception as e:
            print(f"❌ Failed to send declaration email: {str(e)}")
            # Don't raise exception for email failure - employee is still created

    # Add these methods to the EmployeeService class in employee_service.py
    def process_employee_declaration(self, declaration_token, data):
        """
        Process employee declaration with password setup
        Business logic layer - validates input and coordinates operations
        """
        try:
            logger.info(
                f"Service: Starting processing for token: {declaration_token[:8]}..."
            )

            new_password = data.get("password")
            confirm_password = data.get("confirm_password")
            logger.info(f"Validating passwords for token: {declaration_token[:8]}...")

            self._validate_declaration_input(new_password, confirm_password)
            logger.info(
                f"Password validation passed for token: {declaration_token[:8]}"
            )

            user_info = self.dao.get_user_and_link_by_token(declaration_token)
            logger.info(
                f"Retrieved user and link info for token: {declaration_token[:8]}"
            )

            if not user_info:
                logger.warning(f"No user/link found for token: {declaration_token[:8]}")
                raise ValueError("Invalid declaration token")

            user, link = user_info["user"], user_info["link"]

            self._validate_link_status(link)
            logger.info(f"Link status validated for token: {declaration_token[:8]}")

            password_hash = generate_password_hash(new_password)
            logger.info(f"Password hashed for user ID: {user.user_id}")

            self.dao.update_user_declaration(
                user.user_id, password_hash, declaration_token
            )
            logger.info(f"User and link updated in DB for user ID: {user.user_id}")

            redirect_url = config.get("FLASK", {}).get("FRONTEND_LOGIN_URL", "/login")
            logger.info(f"Redirect URL fetched: {redirect_url}")

            logger.info(
                f"Declaration completed successfully for user: {user.username} (ID: {user.user_id})"
            )

            return {
                "message": "Declaration completed successfully. You can now login with your new password.",
                "redirect_url": redirect_url,
            }

        except ValueError:
            raise
        except Exception as e:
            logger.error(
                f"Service: Failed to process declaration for token {declaration_token[:8]}...: {str(e)}"
            )
            raise Exception(f"Failed to process declaration: {str(e)}")

    def _validate_declaration_input(self, password, confirm_password):
        """
        Validate declaration input data
        Private method for business logic validation
        """
        if not password or not confirm_password:
            raise ValueError("Password and confirm password are required")

        if password != confirm_password:
            raise ValueError("Passwords do not match")

        if len(password.strip()) == 0:
            raise ValueError("Password cannot be empty")

    def _validate_link_status(self, link):
        """
        Validate link status and expiry
        Private method for business logic validation
        """
        from datetime import datetime, timezone

        if link.status == "USED":
            raise ValueError("Declaration link has already been used")

        if link.valid_until < datetime.now(timezone.utc):
            # Mark link as expired in database
            self.dao.update_link_status(link.code, "EXPIRED")
            raise ValueError("Declaration link has expired")
