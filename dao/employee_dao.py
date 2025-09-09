from models.user import User, db
from models.employee import Employee
from models.link import Link
from models.user import User
from models.role import Role
import logging, os

from datetime import datetime, timezone, timedelta
import secrets


# Now create the logger
logger = logging.getLogger(__name__)


class EmployeeDAO:
    def create_employee_with_user_transaction(
        self, user_data, employee_data, link_data, created_by_user_id, declaration_token
    ):
        """
        Creates user, employee, and declaration link in a single transaction
        🔧 FIX: Added declaration_token parameter to ensure consistency
        """
        try:
            logger.info("=== Starting database transaction ===")
            logger.info(
                f"Creating user, employee, and link with token: {declaration_token[:8]}...{declaration_token[-8:]}"
            )

            # Start transaction
            # Create User record
            new_user = User(
                username=user_data["username"],
                email=user_data["email"],
                password_hash=user_data["password_hash"],
                tenant_id=user_data["tenant_id"],
                first_name=user_data["first_name"],
                last_name=user_data["last_name"],
                status="active",
                created_by=created_by_user_id,
                last_modified_by=created_by_user_id,
                is_declared=False,
                declaration_token=declaration_token,  # 🔧 FIX: Use the passed token
                role_id=user_data["role_id"],
            )
            db.session.add(new_user)
            db.session.flush()  # Get user_id without committing

            logger.info(f"User record created with ID: {new_user.user_id}")
            logger.info(f"User declaration token set to: {new_user.declaration_token}")

            # Create Employee record
            new_employee = Employee(
                tenant_id=employee_data["tenant_id"],
                user_id=new_user.user_id,
                username=employee_data["username"],
                role_id=employee_data["role_id"],
                is_active=True,
                country_code=employee_data.get("country_code", "+1"),  # Add this
                phone_num=employee_data.get("phone_num"),  # Add this
            )
            db.session.add(new_employee)
            db.session.flush()  # Get employee_id without committing

            logger.info(f"Employee record created with ID: {new_employee.emp_id}")

            # 🔧 FIX: Create Link record using the SAME token
            new_link = Link(
                user_id=new_user.user_id,
                link=link_data["link"],
                code=declaration_token,  # 🔧 FIX: Use the passed token, not generate new one
                valid_until=link_data["valid_until"],
                status="OPEN",
                is_one_time_use=True,
                reason_code="EMPLOYEE_DECLARATION",
                created_by=created_by_user_id,
                last_modified_by=created_by_user_id,
            )
            db.session.add(new_link)
            db.session.flush()  # Get link_id without committing

            logger.info(f"Link record created with ID: {new_link.id}")
            logger.info(f"Link code set to: {new_link.code}")

            # Final verification before commit
            logger.info("=== Token Consistency Check ===")
            logger.info(f"User declaration_token: {new_user.declaration_token}")
            logger.info(f"Link code: {new_link.code}")
            logger.info(f"Original token: {declaration_token}")

            if new_user.declaration_token == new_link.code == declaration_token:
                logger.info("✅ All tokens match - consistency verified")
            else:
                logger.error("❌ Token consistency check failed!")
                raise Exception("Token mismatch detected during transaction")

            # Commit all changes
            db.session.commit()
            logger.info("=== Database transaction committed successfully ===")

            return {
                "user": new_user,
                "employee": new_employee,
                "link": new_link,
                "declaration_token": declaration_token,
            }

        except Exception as e:
            logger.error(f"Database transaction failed: {str(e)}")
            logger.error(f"Rolling back transaction...")
            db.session.rollback()
            raise e

    def get_employee_by_id(self, emp_id):
        """Get employee by ID with user and role details"""
        logger.info(f"Fetching employee by emp_id: {emp_id}")
        return (
            db.session.query(Employee)
            .join(User)
            .filter(Employee.emp_id == emp_id)
            .first()
        )

    def get_employee_by_user_id(self, user_id):
        """Get employee by user ID"""
        logger.info(f"Fetching employee by user_id: {user_id}")
        return Employee.query.filter_by(user_id=user_id).first()

    def get_all_employees(self, tenant_id=None):
        """Get all employees, optionally filtered by tenant"""
        if tenant_id:
            logger.info(f"Fetching all employees for tenant_id: {tenant_id}")
        else:
            logger.info("Fetching all employees (no tenant filter)")
        query = db.session.query(Employee).join(User)
        if tenant_id:
            query = query.filter(Employee.tenant_id == tenant_id)
        return query.all()

    # def update_employee(self, emp_id, employee_data, user_data, updated_by_user_id):
    #     """Update employee and user data in transaction"""
    #     logger.info(f"Updating employee with emp_id: {emp_id} by user_id: {updated_by_user_id}")
    #     logger.info(f"Updating employee with data: {employee_data}")
    #     try:
    #         employee = Employee.query.get(emp_id)
    #         if not employee:
    #             logger.info(f"No employee found with emp_id: {emp_id}")
    #             return None
    #
    #         user = User.query.get(employee.user_id)
    #         if not user:
    #             logger.info(f"No user found with user_id: {employee.user_id}")
    #             return None
    #
    #         # Map emp_role to role_id
    #         role_name = employee_data.pop('emp_role', None)
    #         if role_name:
    #             role = Role.query.filter_by(role_name=role_name).first()
    #             if role:
    #                 employee.role_id = role.role_id
    #                 user.role_id = role.role_id
    #                 logger.info(f"Mapped role '{role_name}' to role_id {role.role_id} and updated employee")
    #             else:
    #                 logger.warning(f"Role '{role_name}' not found in Role table")
    #
    #         # Update employee fields
    #         for key, value in employee_data.items():
    #             if hasattr(employee, key):
    #                 setattr(employee, key, value)
    #                 logger.info(f"Updated Employee field '{key}' to '{value}'")
    #             else:
    #                 logger.warning(f"Employee has no attribute named '{key}'")
    #
    #         # Update user fields
    #         for key, value in user_data.items():
    #             if hasattr(user, key):
    #                 setattr(user, key, value)
    #                 logger.info(f"Updated User field '{key}' to '{value}'")
    #             else:
    #                 logger.warning(f"User has no attribute named '{key}'")
    #
    #         if 'is_active' in employee_data:
    #             user.status = 'active' if employee_data['is_active'] else 'inactive'
    #             logger.info(f"User status set to: {user.status}")
    #
    #         user.last_modified_by = updated_by_user_id
    #         employee.date_updated = datetime.now(timezone.utc)
    #
    #         db.session.commit()
    #         logger.info(f"Successfully updated employee with emp_id: {emp_id}")
    #         return employee
    #
    #     except Exception as e:
    #         logger.error(f"Error updating employee with emp_id: {emp_id} - {e}")
    #         db.session.rollback()
    #         raise e
    # 1. Updated DAO Method (employee_dao.py)
    def update_employee(self, emp_id, employee_data, user_data, updated_by_user_id):
        """Update employee and user data in transaction with change tracking"""
        logger.info(
            f"Updating employee with emp_id: {emp_id} by user_id: {updated_by_user_id}"
        )

        try:
            employee = Employee.query.get(emp_id)
            if not employee:
                logger.info(f"No employee found with emp_id: {emp_id}")
                return None, None

            user = User.query.get(employee.user_id)
            if not user:
                logger.info(f"No user found with user_id: {employee.user_id}")
                return None, None

            # Track changes
            changes_tracked = {}

            # Map emp_role to role_id and track changes
            role_name = employee_data.pop("emp_role", None)
            if role_name:
                role = Role.query.filter_by(role_name=role_name).first()
                if role:
                    # Get current role name for tracking
                    current_role = Role.query.get(employee.role_id)
                    current_role_name = current_role.role_name if current_role else None

                    if current_role_name != role_name:
                        changes_tracked["emp_role"] = {
                            "old": current_role_name,
                            "new": role_name,
                        }
                        employee.role_id = role.role_id
                        user.role_id = role.role_id
                        logger.info(
                            f"Role changed from '{current_role_name}' to '{role_name}'"
                        )

            # Track user field changes first (including names)
            name_changed = False
            for key, value in user_data.items():
                if hasattr(user, key):
                    current_value = getattr(user, key)
                    if current_value != value:
                        changes_tracked[key] = {"old": current_value, "new": value}
                        setattr(user, key, value)
                        logger.info(
                            f"User field '{key}' changed from '{current_value}' to '{value}'"
                        )

                        # Check if name fields changed
                        if key in ["first_name", "last_name"]:
                            name_changed = True

            # Update username in both tables if names changed
            if name_changed:
                # Create new username from updated names
                new_username = f"{user.first_name.lower()}_{user.last_name.lower()}"

                # Update username in both User and Employee tables
                if user.username != new_username:
                    changes_tracked["username"] = {
                        "old": user.username,
                        "new": new_username,
                    }
                    user.username = new_username
                    employee.username = new_username  # Keep both tables in sync
                    logger.info(
                        f"Username updated to '{new_username}' in both User and Employee tables"
                    )

            # Track employee field changes
            for key, value in employee_data.items():
                if hasattr(employee, key):
                    current_value = getattr(employee, key)
                    if current_value != value:
                        changes_tracked[key] = {"old": current_value, "new": value}
                        setattr(employee, key, value)
                        logger.info(
                            f"Employee field '{key}' changed from '{current_value}' to '{value}'"
                        )

            # Handle is_active to status mapping
            if "is_active" in employee_data:
                new_status = "active" if employee_data["is_active"] else "inactive"
                if user.status != new_status:
                    changes_tracked["status"] = {"old": user.status, "new": new_status}
                    user.status = new_status
                    logger.info(
                        f"User status changed from '{user.status}' to '{new_status}'"
                    )

            # Only proceed if there are actual changes
            if not changes_tracked:
                logger.info(f"No changes detected for employee {emp_id}")
                return employee, None

            # Update metadata
            user.last_modified_by = updated_by_user_id
            employee.date_updated = datetime.now(timezone.utc)

            db.session.commit()

            logger.info(
                f"Successfully updated employee {emp_id} with {len(changes_tracked)} field changes"
            )
            return employee, changes_tracked

        except Exception as e:
            logger.error(f"Error updating employee with emp_id: {emp_id} - {e}")
            db.session.rollback()
            raise e

    def delete_employee(self, emp_id, deleted_by_user_id):
        """Soft delete employee (deactivate)"""
        logger.info(
            f"Soft deleting employee with emp_id: {emp_id} by user_id: {deleted_by_user_id}"
        )
        try:
            employee = Employee.query.get(emp_id)
            if not employee:
                logger.info(f"No employee found with emp_id: {emp_id}")
                return None

            user = User.query.get(employee.user_id)

            employee.is_active = False
            user.status = "inactive"
            user.last_modified_by = deleted_by_user_id
            employee.date_updated = datetime.now(timezone.utc)

            db.session.commit()
            logger.info(f"Successfully soft deleted employee with emp_id: {emp_id}")
            return employee

        except Exception as e:
            logger.error(f"Error soft deleting employee with emp_id: {emp_id} - {e}")
            db.session.rollback()
            raise e

    def get_employees_by_role(self, emp_role, tenant_id=None):
        """Get employees by role"""
        logger.info(
            f"Fetching employees with role: {emp_role}"
            + (f" and tenant_id: {tenant_id}" if tenant_id else "")
        )
        query = Employee.query.filter_by(emp_role=emp_role, is_active=True)
        if tenant_id:
            query = query.filter_by(tenant_id=tenant_id)
        return query.all()

    def update_link_status(self, code, status, updated_by_user_id):
        """Update link status"""
        logger.info(
            f"Updating link status for code: {code} to '{status}' by user_id: {updated_by_user_id}"
        )
        try:
            link = Link.query.filter_by(code=code).first()
            if link:
                link.status = status
                link.last_modified_by = updated_by_user_id
                link.last_modified_date = datetime.now(timezone.utc)
                db.session.commit()
                logger.info(f"Successfully updated link status for code: {code}")
                return link
            logger.info(f"No link found for code: {code}")
            return None
        except Exception as e:
            logger.error(f"Error updating link status for code: {code} - {e}")
            db.session.rollback()
            raise e

    def get_user_and_link_by_token(self, declaration_token):
        """
        Get user and link information by declaration token
        Returns dict with user and link objects or None if not found
        """
        try:
            logger.info(
                f"DAO: Fetching user and link for token: {declaration_token[:8]}..."
            )

            user = User.query.filter_by(declaration_token=declaration_token).first()
            link = Link.query.filter_by(code=declaration_token).first()

            if user and link:
                logger.info(
                    f"DAO: User and link found for token: {declaration_token[:8]} (User ID: {user.user_id})"
                )
                return {"user": user, "link": link}

            logger.warning(
                f"DAO: No user or link found for token: {declaration_token[:8]}"
            )
            return None

        except Exception as e:
            logger.error(
                f"DAO: Error retrieving user/link for token {declaration_token[:8]}...: {str(e)}"
            )
            raise Exception(f"Database error retrieving user and link: {str(e)}")

    def update_user_declaration(self, user_id, password_hash, declaration_token):
        """
        Update user declaration status and password in a transaction
        Also updates link status to USED
        """
        try:
            # Get user and link
            user = User.query.get(user_id)
            link = Link.query.filter_by(code=declaration_token).first()

            if not user or not link:
                raise Exception("User or link not found")

            # Update user
            user.password_hash = password_hash
            user.is_declared = True
            user.last_modified_by = user_id
            user.last_modified_date = datetime.now(timezone.utc)

            # Update link status
            link.status = "USED"
            link.last_modified_by = user_id
            link.last_modified_date = datetime.now(timezone.utc)

            # Commit transaction
            db.session.commit()

            return {"user": user, "link": link}

        except Exception as e:
            db.session.rollback()
            raise Exception(f"Database error updating declaration: {str(e)}")

    def update_link_status(self, code, status, updated_by_user_id):
        """Update link status"""
        try:
            logger.info(
                f"Updating link status to '{status}' for code: {code[:8]}...{code[-8:]}"
            )

            link = Link.query.filter_by(code=code).first()
            if link:
                old_status = link.status
                link.status = status
                link.last_modified_by = updated_by_user_id
                link.last_modified_date = datetime.now(timezone.utc)
                db.session.commit()

                logger.info(f"Link status updated: {old_status} → {status}")
                return link
            else:
                logger.warning(f"Link not found for code: {code[:8]}...{code[-8:]}")
                return None

        except Exception as e:
            logger.error(f"Failed to update link status: {str(e)}")
            db.session.rollback()
            raise e
