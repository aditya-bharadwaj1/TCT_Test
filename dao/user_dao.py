# from models.user import User
# from models.user import db

# class UserDAO:
#     def get_by_email(self, email):
#         return User.query.filter_by(email=email).first()

#     def create_user(self, user):
#         db.session.add(user)
#         db.session.commit()
#         return user
#     def get_user_by_id(self, user_id):
#         return db.session.query(User).filter_by(user_id=user_id, status='active').first()
from models.user import User
from models.user import db
from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)

class UserDAO:
    def get_by_email(self, email):
        return User.query.filter_by(email=email).first()

    def create_user(self, user):
        db.session.add(user)
        db.session.commit()
        return user
    
    def get_user_by_id(self, user_id):
        return db.session.query(User).filter_by(user_id=user_id, status='active').first()

    def update_user_password(self, user_id, password_hash):
        """
        Update user password in database
        """
        try:
            logger.info(f"Updating password for user_id: {user_id}")
            
            user = User.query.get(user_id)
            if not user:
                raise ValueError(f"User not found with ID: {user_id}")
            
            # Update password and metadata
            user.password_hash = password_hash
            user.last_modified_date = datetime.now(timezone.utc)
            user.last_modified_by = user_id  # Self-modified
            
            db.session.commit()
            logger.info(f"Password updated successfully for user_id: {user_id}")
            
            return user
            
        except Exception as e:
            logger.error(f"Failed to update password for user_id {user_id}: {str(e)}")
            db.session.rollback()
            raise Exception(f"Database error updating password: {str(e)}")