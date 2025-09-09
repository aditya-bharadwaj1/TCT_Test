# from dao.user_dao import UserDAO
# from werkzeug.security import check_password_hash, generate_password_hash
# from models.user import User
# from models.role import Role
# class UserService:
#     def __init__(self):
#         self.dao = UserDAO()

#     def login(self, email, password):
#         user = self.dao.get_by_email(email)
#         if not user or not check_password_hash(user.password_hash, password):
#             return None
#         if user.status.lower() != 'active':
#             return 'inactive'
#         return user
from dao.user_dao import UserDAO
from werkzeug.security import check_password_hash, generate_password_hash
from models.user import User
from models.role import Role
import secrets
import string
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from config.config_loader import load_config
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

class UserService:
    def __init__(self):
        self.dao = UserDAO()
        self.config = load_config()

    def login(self, email, password):
        user = self.dao.get_by_email(email)
        if not user or not check_password_hash(user.password_hash, password):
            return None
        if user.status.lower() != 'active':
            return 'inactive'
        return user

    def process_forgot_password(self, email, first_name, last_name, activity_log_service):
        """
        Process forgot password request with activity logging
        """
        try:
            logger.info(f"Processing forgot password request for email: {email}")
            
            # Validate user exists and details match
            user = self._validate_user_details(email, first_name, last_name)
            
            # Generate new password
            new_password = self._generate_secure_password()
            logger.info(f"Generated new password for user: {user.username}")
            
            # Update user password in database
            password_hash = generate_password_hash(new_password)
            self.dao.update_user_password(user.user_id, password_hash)
            logger.info(f"Password updated in database for user: {user.username}")
            
            # Log successful password reset activity
            try:
                activity_log_service.log_user_login(
                    user_id=user.user_id,
                    activity_type_id=3,  # AUTH003 - Password reset
                    username=user.username,
                    status="SUCCESS",
                    comments=f"Password reset successful for user: {user.username} via forgot password"
                )
                logger.info(f"Activity logged for password reset: {user.username}")
            except Exception as log_error:
                logger.error(f"Failed to log password reset activity: {str(log_error)}")
            
            # Try to send email with new password
            try:
                self._send_password_reset_email(user, new_password)
                logger.info(f"Password reset email sent to: {email}")
                
                return {
                    'message': 'A new password has been sent to your email address. Please check your inbox and login with the new password.'
                }
                
            except Exception as email_error:
                logger.error(f"Failed to send email to {email}: {str(email_error)}")
                
                # Email failed, but password is already updated and logged
                return {
                    'message': f'Your password has been reset successfully. However, we could not send the email. Please contact your administrator for the new password. New password: {new_password}',
                    'password_in_response': new_password,
                    'email_error': True
                }
            
        except ValueError as ve:
            # Log failed password reset attempt
            try:
                failed_user = User.query.filter_by(email=email).first()
                if failed_user:
                    activity_log_service.log_user_login(
                        user_id=failed_user.user_id,
                        activity_type_id=3,  # AUTH003 - Password reset
                        username=failed_user.username,
                        status="FAILED",
                        comments=f"Password reset failed for user: {failed_user.username} - {str(ve)}"
                    )
            except Exception as log_error:
                logger.error(f"Failed to log failed password reset: {str(log_error)}")
            raise ve
        except Exception as e:
            logger.error(f"Failed to process forgot password for {email}: {str(e)}")
            raise Exception(f"Failed to process password reset: {str(e)}")

    def change_password(self, email, current_password, new_password, activity_log_service):
        """
        Change user password after validating current password with activity logging
        """
        try:
            logger.info(f"Processing password change request for email: {email}")
            
            # Validate current credentials
            user = self._validate_current_credentials(email, current_password)
            
            # Validate new password
            self._validate_new_password(new_password)
            
            # Update password in database
            password_hash = generate_password_hash(new_password)
            self.dao.update_user_password(user.user_id, password_hash)
            logger.info(f"Password changed successfully for user: {user.username}")
            
            # Log successful password change activity
            try:
                activity_log_service.log_user_login(
                    user_id=user.user_id,
                    activity_type_id=4,  # AUTH004 - Password change
                    username=user.username,
                    status="SUCCESS",
                    comments=f"Password change successful for user: {user.username} via reset password"
                )
                logger.info(f"Activity logged for password change: {user.username}")
            except Exception as log_error:
                logger.error(f"Failed to log password change activity: {str(log_error)}")
            
            # Send confirmation email
            try:
                self._send_password_change_confirmation_email(user)
                logger.info(f"Password change confirmation email sent to: {email}")
            except Exception as email_error:
                logger.warning(f"Failed to send confirmation email to {email}: {str(email_error)}")
                # Don't fail the password change if email fails
            
            return {
                'message': 'Your password has been changed successfully. Please use your new password for future logins.'
            }
            
        except ValueError as ve:
            # Log failed password change attempt
            try:
                failed_user = User.query.filter_by(email=email).first()
                if failed_user:
                    activity_log_service.log_user_login(
                        user_id=failed_user.user_id,
                        activity_type_id=4,  # AUTH004 - Password change
                        username=failed_user.username,
                        status="FAILED",
                        comments=f"Password change failed for user: {failed_user.username} - {str(ve)}"
                    )
            except Exception as log_error:
                logger.error(f"Failed to log failed password change: {str(log_error)}")
            raise ve
        except Exception as e:
            logger.error(f"Failed to change password for {email}: {str(e)}")
            raise Exception(f"Failed to change password: {str(e)}")

    def _validate_current_credentials(self, email, current_password):
        """
        Validate current email and password
        """
        user = self.dao.get_by_email(email)
        
        if not user:
            logger.warning(f"Password change failed: User not found for email {email}")
            raise ValueError("Invalid email or current password")
        
        if user.status.lower() != 'active':
            logger.warning(f"Password change failed: User account inactive for email {email}")
            raise ValueError("User account is not active")
        
        if not check_password_hash(user.password_hash, current_password):
            logger.warning(f"Password change failed: Invalid current password for email {email}")
            raise ValueError("Invalid email or current password")
        
        logger.info(f"Current credentials validated for user: {user.username}")
        return user

    def _validate_new_password(self, new_password):
        """
        Validate new password requirements
        """
        if not new_password or len(new_password.strip()) < 6:
            raise ValueError("New password must be at least 6 characters long")
        
        if len(new_password) > 128:
            raise ValueError("New password must be less than 128 characters")

    def _validate_user_details(self, email, first_name, last_name):
        """
        Validate user exists and provided details match
        """
        user = self.dao.get_by_email(email)
        
        if not user:
            logger.warning(f"Password reset failed: User not found for email {email}")
            raise ValueError("User not found with the provided email address")
        
        if user.status.lower() != 'active':
            logger.warning(f"Password reset failed: User account inactive for email {email}")
            raise ValueError("User account is not active")
        
        if (user.first_name.lower().strip() != first_name.lower().strip() or 
            user.last_name.lower().strip() != last_name.lower().strip()):
            logger.warning(f"Password reset failed: Name mismatch for email {email}")
            raise ValueError("The provided details do not match our records")
        
        logger.info(f"User validation successful for: {user.username} ({email})")
        return user

    def _generate_secure_password(self, length=12):
        """
        Generate a secure random password
        """
        lowercase = string.ascii_lowercase
        uppercase = string.ascii_uppercase
        digits = string.digits
        special_chars = "!@#$%&*"
        
        password = [
            secrets.choice(lowercase),
            secrets.choice(uppercase),
            secrets.choice(digits),
            secrets.choice(special_chars)
        ]
        
        all_chars = lowercase + uppercase + digits + special_chars
        for _ in range(length - 4):
            password.append(secrets.choice(all_chars))
        
        secrets.SystemRandom().shuffle(password)
        return ''.join(password)

    def _send_password_reset_email(self, user, new_password):
        """
        Send password reset email using template from config
        """
        try:
            email_config = self.config['EMAIL']
            template = self.config['EMAIL_TEMPLATES']['FORGOT_PASSWORD']
            
            subject = template['SUBJECT']
            html_template = template['HTML']
            
            html_body = html_template.format(
                first_name=user.first_name,
                email=user.email,
                new_password=new_password
            )
            
            self._send_email(user.email, subject, html_body, email_config)
            logger.info(f"Password reset email sent successfully to: {user.email}")
            
        except Exception as e:
            logger.error(f"Failed to send password reset email to {user.email}: {str(e)}")
            raise Exception(f"Failed to send password reset email: {str(e)}")

    def _send_password_change_confirmation_email(self, user):
        """
        Send password change confirmation email using template from config
        """
        try:
            email_config = self.config['EMAIL']
            template = self.config['EMAIL_TEMPLATES']['CHANGE_PASSWORD']
            
            subject = template['SUBJECT']
            html_template = template['HTML']
            
            change_date = datetime.now(timezone.utc).strftime("%B %d, %Y at %I:%M %p UTC")
            
            html_body = html_template.format(
                first_name=user.first_name,
                email=user.email,
                change_date=change_date
            )
            
            self._send_email(user.email, subject, html_body, email_config)
            logger.info(f"Password change confirmation email sent to: {user.email}")
            
        except Exception as e:
            logger.error(f"Failed to send password change confirmation email: {str(e)}")
            raise e

    def _send_email(self, to_email, subject, html_body, email_config):
        """
        Common email sending method
        """
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = email_config['MAIL_DEFAULT_SENDER']
        msg['To'] = to_email
        
        html_part = MIMEText(html_body, 'html')
        msg.attach(html_part)
        
        smtp_server = smtplib.SMTP(email_config['MAIL_SERVER'], email_config['MAIL_PORT'])
        smtp_server.starttls()
        smtp_server.login(email_config['MAIL_USERNAME'], email_config['MAIL_PASSWORD'])
        smtp_server.send_message(msg)
        smtp_server.quit()