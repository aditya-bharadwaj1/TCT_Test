# from dao.assignment_dao import AssignmentDAO
# from models.employee import Employee
# from models import db
# import logging

# logger = logging.getLogger(__name__)

# # class AssignmentService:
    
# #     def __init__(self):
# #         self.dao = AssignmentDAO()
    
# #     def get_assignment_users(self, tenant_id):
# #         """
# #         Get all assignment users grouped by role with business logic and formatting
# #         """
# #         try:
# #             logger.info(f"Service: Getting assignment users for tenant {tenant_id}")

# #             # Get data from DAO
# #             results = self.dao.get_assignment_users_by_roles(tenant_id)

# #             # Define the roles we want for assignments
# #             assignment_roles = [
# #                 'Day Shift Executive',
# #                 'Night Shift Lead', 
# #                 'Night Shift Executive',
# #                 'Quality Control'
# #             ]

# #             # Group users by role
# #             users_by_role = {}
# #             for role_name in assignment_roles:
# #                 users_by_role[role_name] = []

# #             for row in results:
# #                 emp_id, user_id, first_name, last_name, role_name = row
# #                 full_name = f"{first_name} {last_name}".strip()
                
# #                 user_data = {
# #                     'emp_id': emp_id,
# #                     'user_id': user_id,
# #                     'name': full_name
# #                 }
                
# #                 users_by_role[role_name].append(user_data)

# #             # Log counts for each role
# #             total_users = 0
# #             for role_name, users in users_by_role.items():
# #                 logger.info(f"Service: {role_name}: {len(users)} users")
# #                 total_users += len(users)

# #             logger.info(f"Service: Returning {total_users} assignment users across {len(assignment_roles)} roles")

# #             return {
# #                 'users_by_role': users_by_role,
# #                 'total_users': total_users,
# #                 'roles_count': len(assignment_roles)
# #             }

# #         except Exception as e:
# #             logger.error(f"Service: Error getting assignment users: {str(e)}")
# #             raise Exception(f"Failed to retrieve assignment users: {str(e)}")
    
# #     def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
# #         """
# #         Assign verification with business logic
# #         """
# #         try:
# #             logger.info(f"Service: Processing assignment for verification {verification_id}")
            
# #             # FIX: Validate assigned_to employee exists and is active using db.session.query
# #             assigned_to_employee = db.session.query(Employee).filter(
# #                 Employee.emp_id == assigned_to_emp_id,
# #                 Employee.tenant_id == tenant_id,
# #                 Employee.is_active == True
# #             ).first()
            
# #             if not assigned_to_employee:
# #                 raise ValueError(f"Employee {assigned_to_emp_id} not found or inactive")
            
# #             # Perform assignment through DAO
# #             updated_verification = self.dao.assign_verification(
# #                 verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id
# #             )
            
# #             # Get assigned employee details with role using the DAO method
# #             assigned_employee_details = self.dao.get_employee_with_role_by_emp_id(
# #                 assigned_to_emp_id, tenant_id
# #             )
            
# #             if assigned_employee_details:
# #                 emp_id, user_id, first_name, last_name, role_name = assigned_employee_details
# #                 assigned_name = f"{first_name} {last_name}".strip()
# #             else:
# #                 # Fallback: get basic employee info
# #                 assigned_name = f"{assigned_to_employee.user.first_name} {assigned_to_employee.user.last_name}".strip()
# #                 role_name = "Unknown Role"
            
# #             logger.info(f"Service: Assignment completed successfully")
            
# #             return {
# #                 'verification': updated_verification,
# #                 'assigned_to': {
# #                     'emp_id': assigned_to_emp_id,
# #                     'name': assigned_name,
# #                     'role': role_name
# #                 }
# #             }
            
# #         except ValueError as e:
# #             logger.warning(f"Service: Validation error: {str(e)}")
# #             raise e
# #         except Exception as e:
# #             logger.error(f"Service: Error in assignment: {str(e)}")
# #             raise Exception(f"Failed to assign verification: {str(e)}")
# class AssignmentService:
    
#     def __init__(self):
#         self.dao = AssignmentDAO()
    
#     def get_assignment_users(self, tenant_id):
#         """
#         Get all assignment users grouped by role with business logic and formatting
#         """
#         try:
#             logger.info(f"Service: Getting assignment users for tenant {tenant_id}")

#             # Get data from DAO
#             results = self.dao.get_assignment_users_by_roles(tenant_id)

#             # Define the roles we want for assignments
#             assignment_roles = [
#                 'Day Shift Executive',
#                 'Night Shift Lead', 
#                 'Night Shift Executive',
#                 'Quality Control'
#             ]

#             # Group users by role
#             users_by_role = {}
#             for role_name in assignment_roles:
#                 users_by_role[role_name] = []

#             for row in results:
#                 emp_id, user_id, first_name, last_name, role_name = row
#                 full_name = f"{first_name} {last_name}".strip()
                
#                 user_data = {
#                     'emp_id': emp_id,
#                     'user_id': user_id,
#                     'name': full_name
#                 }
                
#                 users_by_role[role_name].append(user_data)

#             # Log counts for each role
#             total_users = 0
#             for role_name, users in users_by_role.items():
#                 logger.info(f"Service: {role_name}: {len(users)} users")
#                 total_users += len(users)

#             logger.info(f"Service: Returning {total_users} assignment users across {len(assignment_roles)} roles")

#             return {
#                 'users_by_role': users_by_role,
#                 'total_users': total_users,
#                 'roles_count': len(assignment_roles)
#             }

#         except Exception as e:
#             logger.error(f"Service: Error getting assignment users: {str(e)}")
#             raise Exception(f"Failed to retrieve assignment users: {str(e)}")
    
#     # def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#     #     """
#     #     Assign verification with business logic
#     #     """
#     #     try:
#     #         logger.info(f"Service: Processing assignment for verification {verification_id}")
            
#     #         # Validate assigned_to employee exists and is active
#     #         assigned_to_employee = Employee.query.filter_by(
#     #             emp_id=assigned_to_emp_id,
#     #             tenant_id=tenant_id,
#     #             is_active=True
#     #         ).first()
            
#     #         if not assigned_to_employee:
#     #             raise ValueError(f"Employee {assigned_to_emp_id} not found or inactive")
            
#     #         # Perform assignment through DAO
#     #         updated_verification = self.dao.assign_verification(
#     #             verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id
#     #         )
            
#     #         # Get assigned employee details with role
#     #         assigned_employee_details = self.dao.get_employee_with_role_by_emp_id(
#     #             assigned_to_emp_id, tenant_id
#     #         )
            
#     #         if assigned_employee_details:
#     #             emp_id, user_id, first_name, last_name, role_name = assigned_employee_details
#     #             assigned_name = f"{first_name} {last_name}".strip()
#     #         else:
#     #             assigned_name = "Unknown Employee"
#     #             role_name = "Unknown Role"
            
#     #         logger.info(f"Service: Assignment completed successfully")
            
#     #         return {
#     #             'verification': updated_verification,
#     #             'assigned_to': {
#     #                 'emp_id': assigned_to_emp_id,
#     #                 'name': assigned_name,
#     #                 'role': role_name
#     #             }
#     #         }
            
#     #     except ValueError as e:
#     #         logger.warning(f"Service: Validation error: {str(e)}")
#     #         raise e
#     #     except Exception as e:
#     #         logger.error(f"Service: Error in assignment: {str(e)}")
#     #         raise Exception(f"Failed to assign verification: {str(e)}")
#     def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#         """
#         Assign verification with business logic and status update
#         """
#         try:
#             logger.info(f"Service: Processing assignment for verification {verification_id}")
            
#             # Validate assigned_to employee exists and is active
#             assigned_to_employee = Employee.query.filter_by(
#                 emp_id=assigned_to_emp_id,
#                 tenant_id=tenant_id,
#                 is_active=True
#             ).first()
            
#             if not assigned_to_employee:
#                 raise ValueError(f"Employee {assigned_to_emp_id} not found or inactive")
            
#             # Perform assignment through DAO (now includes status update)
#             updated_verification = self.dao.assign_verification(
#                 verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id
#             )
            
#             # Get assigned employee details with role
#             assigned_employee_details = self.dao.get_employee_with_role_by_emp_id(
#                 assigned_to_emp_id, tenant_id
#             )
            
#             if assigned_employee_details:
#                 emp_id, user_id, first_name, last_name, role_name = assigned_employee_details
#                 assigned_name = f"{first_name} {last_name}".strip()
#             else:
#                 assigned_name = "Unknown Employee"
#                 role_name = "Unknown Role"
            
#             logger.info(f"Service: Assignment completed successfully with status update to 'In Progress'")
            
#             return {
#                 'verification': updated_verification,
#                 'assigned_to': {
#                     'emp_id': assigned_to_emp_id,
#                     'name': assigned_name,
#                     'role': role_name
#                 },
#                 'status_updated': True,
#                 'new_status': 'In Progress'
#             }
            
#         except ValueError as e:
#             logger.warning(f"Service: Validation error: {str(e)}")
#             raise e
#         except Exception as e:
#             logger.error(f"Service: Error in assignment: {str(e)}")
#             raise Exception(f"Failed to assign verification: {str(e)}")
# from dao.assignment_dao import AssignmentDAO
# from models.employee import Employee
# from models import db
# import logging

# logger = logging.getLogger(__name__)

# class AssignmentService:
    
#     def __init__(self):
#         self.dao = AssignmentDAO()
    
#     def get_assignment_users(self, tenant_id):
#         """
#         Get all assignment users grouped by role with business logic and formatting
#         """
#         try:
#             logger.info(f"Service: Getting assignment users for tenant {tenant_id}")

#             # Get data from DAO
#             results = self.dao.get_assignment_users_by_roles(tenant_id)

#             # Define the roles we want for assignments
#             assignment_roles = [
#                 'Day Shift Executive',
#                 'Night Shift Lead', 
#                 'Night Shift Executive',
#                 'Quality Control'
#             ]

#             # Group users by role
#             users_by_role = {}
#             for role_name in assignment_roles:
#                 users_by_role[role_name] = []

#             for row in results:
#                 emp_id, user_id, first_name, last_name, role_name = row
#                 full_name = f"{first_name} {last_name}".strip()
                
#                 user_data = {
#                     'emp_id': emp_id,
#                     'user_id': user_id,
#                     'name': full_name
#                 }
                
#                 users_by_role[role_name].append(user_data)

#             # Log counts for each role
#             total_users = 0
#             for role_name, users in users_by_role.items():
#                 logger.info(f"Service: {role_name}: {len(users)} users")
#                 total_users += len(users)

#             logger.info(f"Service: Returning {total_users} assignment users across {len(assignment_roles)} roles")

#             return {
#                 'users_by_role': users_by_role,
#                 'total_users': total_users,
#                 'roles_count': len(assignment_roles)
#             }

#         except Exception as e:
#             logger.error(f"Service: Error getting assignment users: {str(e)}")
#             raise Exception(f"Failed to retrieve assignment users: {str(e)}")
    

#     def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
#         """
#         Assign verification with business logic and status update
#         """
#         try:
#             logger.info(f"Service: Processing assignment for verification {verification_id}")
            
#             # Validate assigned_to employee exists and is active
#             assigned_to_employee = Employee.query.filter_by(
#                 emp_id=assigned_to_emp_id,
#                 tenant_id=tenant_id,
#                 is_active=True
#             ).first()
            
#             if not assigned_to_employee:
#                 raise ValueError(f"Employee {assigned_to_emp_id} not found or inactive")
            
#             # Perform assignment through DAO (now includes status update)
#             updated_verification = self.dao.assign_verification(
#                 verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id
#             )
            
#             # Get assigned employee details with role
#             assigned_employee_details = self.dao.get_employee_with_role_by_emp_id(
#                 assigned_to_emp_id, tenant_id
#             )
            
#             if assigned_employee_details:
#                 emp_id, user_id, first_name, last_name, role_name = assigned_employee_details
#                 assigned_name = f"{first_name} {last_name}".strip()
#             else:
#                 assigned_name = "Unknown Employee"
#                 role_name = "Unknown Role"
            
#             logger.info(f"Service: Assignment completed successfully with status update to 'In Progress'")
            
#             return {
#                 'verification': updated_verification,
#                 'assigned_to': {
#                     'emp_id': assigned_to_emp_id,
#                     'name': assigned_name,
#                     'role': role_name
#                 },
#                 'status_updated': True,
#                 'new_status': 'In Progress'
#             }
            
#         except ValueError as e:
#             logger.warning(f"Service: Validation error: {str(e)}")
#             raise e
#         except Exception as e:
#             logger.error(f"Service: Error in assignment: {str(e)}")
#             raise Exception(f"Failed to assign verification: {str(e)}")
from dao.assignment_dao import AssignmentDAO
from models.employee import Employee
from models import db
import logging

logger = logging.getLogger(__name__)

class AssignmentService:
    
    def __init__(self):
        self.dao = AssignmentDAO()
    
    def get_assignment_users(self, tenant_id):
        """
        Get all assignment users grouped by role with business logic and formatting
        """
        try:
            logger.info(f"Service: Getting assignment users for tenant {tenant_id}")

            # Get data from DAO
            results = self.dao.get_assignment_users_by_roles(tenant_id)

            # Define the roles we want for assignments
            assignment_roles = [
                'Day Shift Executive',
                'Night Shift Lead', 
                'Night Shift Executive',
                'Quality Control'
            ]

            # Group users by role
            users_by_role = {}
            for role_name in assignment_roles:
                users_by_role[role_name] = []

            for row in results:
                emp_id, user_id, first_name, last_name, role_name = row
                full_name = f"{first_name} {last_name}".strip()
                
                user_data = {
                    'emp_id': emp_id,
                    'user_id': user_id,
                    'name': full_name
                }
                
                users_by_role[role_name].append(user_data)

            # Log counts for each role
            total_users = 0
            for role_name, users in users_by_role.items():
                logger.info(f"Service: {role_name}: {len(users)} users")
                total_users += len(users)

            logger.info(f"Service: Returning {total_users} assignment users across {len(assignment_roles)} roles")

            return {
                'users_by_role': users_by_role,
                'total_users': total_users,
                'roles_count': len(assignment_roles)
            }

        except Exception as e:
            logger.error(f"Service: Error getting assignment users: {str(e)}")
            raise Exception(f"Failed to retrieve assignment users: {str(e)}")

    def assign_verification(self, verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id):
        """
        Assign verification with business logic and status update
        """
        try:
            logger.info(f"Service: Processing assignment for verification {verification_id}")
            
            # Validate assigned_to employee exists and is active
            assigned_to_employee = Employee.query.filter_by(
                emp_id=assigned_to_emp_id,
                tenant_id=tenant_id,
                is_active=True
            ).first()
            
            if not assigned_to_employee:
                raise ValueError(f"Employee {assigned_to_emp_id} not found or inactive")
            
            # Perform assignment through DAO (now includes status update)
            updated_verification = self.dao.assign_verification(
                verification_id, tenant_id, assigned_to_emp_id, assigned_by_user_id
            )
            
            # Get assigned employee details with role
            assigned_employee_details = self.dao.get_employee_with_role_by_emp_id(
                assigned_to_emp_id, tenant_id
            )
            
            if assigned_employee_details:
                emp_id, user_id, first_name, last_name, role_name = assigned_employee_details
                assigned_name = f"{first_name} {last_name}".strip()
            else:
                assigned_name = "Unknown Employee"
                role_name = "Unknown Role"
            
            logger.info(f"Service: Assignment completed successfully with status update to 'In Progress'")
            
            return {
                'verification': updated_verification,
                'assigned_to': {
                    'emp_id': assigned_to_emp_id,
                    'name': assigned_name,
                    'role': role_name
                },
                'status_updated': True,
                'new_status': 'In Progress'
            }
            
        except ValueError as e:
            logger.warning(f"Service: Validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service: Error in assignment: {str(e)}")
            raise Exception(f"Failed to assign verification: {str(e)}")

    # NEW METHODS FOR PRACTICE ASSIGNMENTS

    def create_day_shift_lead_practice_assignments(self, emp_id, tenant_id, practice_ids, created_by_user_id):
        """
        Create assignment rules for Day Shift lead and selected practices
        """
        try:
            logger.info(f"Service: Creating practice assignments for employee {emp_id} with practices {practice_ids}")
            
            if not practice_ids:
                logger.info("Service: No practices selected, skipping assignment rule creation")
                return {
                    'success': True,
                    'rules_created': 0,
                    'message': 'No practices selected for assignment'
                }
            
            # Get practice details
            practices = self.dao.get_active_practices_for_tenant(tenant_id)
            practice_dict = {p['practice_id']: p['practice_name'] for p in practices}
            
            rules_created = []
            rules_skipped = []
            
            for practice_id in practice_ids:
                try:
                    practice_name = practice_dict.get(practice_id, f"Practice {practice_id}")
                    
                    rule_name = f"Practice {practice_name} Default Assignment"
                    description = f"Auto-assign new EV records for {practice_name}"
                    condition = "when EV record created"
                    
                    # Create assignment rule (returns None if duplicate)
                    assignment_rule = self.dao.create_assignment_rule(
                        tenant_id=tenant_id,
                        rule_name=rule_name,
                        description=description,
                        condition=condition,
                        assigned_to_emp_id=emp_id,
                        practice_id=practice_id,
                        created_by_user_id=created_by_user_id
                    )
                    
                    if assignment_rule is not None:
                        # New rule was created
                        rules_created.append({
                            'rule_id': assignment_rule.ruleid,
                            'practice_id': practice_id,
                            'practice_name': practice_name,
                            'rule_name': rule_name
                        })
                        logger.info(f"Service: New assignment rule created for practice {practice_name}")
                    else:
                        # Rule already existed (was skipped or reactivated)
                        rules_skipped.append({
                            'practice_id': practice_id,
                            'practice_name': practice_name,
                            'reason': 'Already exists or reactivated'
                        })
                        logger.info(f"Service: Assignment rule already exists for practice {practice_name}")
                    
                except Exception as e:
                    logger.error(f"Service: Error creating assignment rule for practice {practice_id}: {str(e)}")
                    rules_skipped.append({
                        'practice_id': practice_id,
                        'practice_name': practice_dict.get(practice_id, f"Practice {practice_id}"),
                        'reason': f'Error: {str(e)}'
                    })
                    continue
            
            # Commit after processing all rules
            try:
                db.session.commit()
                logger.info(f"Service: Successfully committed assignment rules. Created: {len(rules_created)}, Skipped: {len(rules_skipped)}")
            except Exception as commit_error:
                logger.error(f"Service: Error committing assignment rules: {str(commit_error)}")
                db.session.rollback()
                raise Exception(f"Failed to save assignment rules: {str(commit_error)}")
            
            return {
                'success': True,
                'rules_created': len(rules_created),
                'rules_skipped': len(rules_skipped),
                'rules': rules_created,
                'skipped_rules': rules_skipped,
                'message': f'Successfully processed {len(practice_ids)} practices: {len(rules_created)} created, {len(rules_skipped)} skipped'
            }
            
        except Exception as e:
            logger.error(f"Service: Error creating practice assignments: {str(e)}")
            try:
                db.session.rollback()
            except:
                pass
            raise Exception(f"Failed to create practice assignments: {str(e)}")

    def get_employee_practice_assignments(self, emp_id, tenant_id):
        """
        Get all practice assignments for an employee
        """
        try:
            logger.info(f"Service: Getting practice assignments for employee {emp_id}")
            
            assignment_rules = self.dao.get_employee_assignment_rules(emp_id, tenant_id)
            
            assignments = []
            for rule in assignment_rules:
                assignments.append({
                    'rule_id': rule.ruleid,
                    'practice_id': rule.practiceid,
                    'practice_name': rule.practicename,
                    'rule_name': rule.rulename,
                    'description': rule.description,
                    'is_active': rule.isactive
                })
            
            logger.info(f"Service: Found {len(assignments)} practice assignments")
            
            return {
                'success': True,
                'assignments': assignments,
                'total_assignments': len(assignments)
            }
            
        except Exception as e:
            logger.error(f"Service: Error getting practice assignments: {str(e)}")
            raise Exception(f"Failed to get practice assignments: {str(e)}")

    def update_day_shift_lead_practice_assignments(self, emp_id, tenant_id, new_practice_ids, updated_by_user_id):
        """
        Update practice assignments for Day Shift lead
        """
        try:
            logger.info(f"Service: Updating practice assignments for employee {emp_id}")
            
            # Get current assignments
            current_assignments = self.dao.get_employee_assignment_rules(emp_id, tenant_id)
            current_practice_ids = [rule.practiceid for rule in current_assignments]
            
            new_practice_ids = new_practice_ids or []
            
            # Find practices to add and remove
            practices_to_add = [pid for pid in new_practice_ids if pid not in current_practice_ids]
            practices_to_remove = [pid for pid in current_practice_ids if pid not in new_practice_ids]
            
            deactivated_count = 0
            added_result = {'rules_created': 0, 'rules': []}
            
            try:
                # Deactivate removed practices
                if practices_to_remove:
                    deactivated_count = self.dao.deactivate_assignment_rules_for_practices(
                        emp_id, tenant_id, practices_to_remove, updated_by_user_id
                    )
                
                # Add new practices
                if practices_to_add:
                    added_result = self.create_day_shift_lead_practice_assignments(
                        emp_id, tenant_id, practices_to_add, updated_by_user_id
                    )
                else:
                    # If only deactivating, commit the deactivation
                    if practices_to_remove:
                        db.session.commit()
                
                logger.info(f"Service: Updated assignments - Added: {added_result['rules_created']}, Deactivated: {deactivated_count}")
                
            except Exception as transaction_error:
                logger.error(f"Service: Transaction error during update: {str(transaction_error)}")
                db.session.rollback()
                raise transaction_error
            
            return {
                'success': True,
                'rules_added': added_result['rules_created'],
                'rules_deactivated': deactivated_count,
                'added_rules': added_result.get('rules', []),
                'message': f'Successfully updated practice assignments: {added_result["rules_created"]} added, {deactivated_count} deactivated'
            }
            
        except Exception as e:
            logger.error(f"Service: Error updating practice assignments: {str(e)}")
            try:
                db.session.rollback()
            except:
                pass
            raise Exception(f"Failed to update practice assignments: {str(e)}")

    def get_active_practices_for_assignment(self, tenant_id):
        """
        Get all active practices available for assignment
        """
        try:
            logger.info(f"Service: Getting active practices for tenant {tenant_id}")
            
            practices = self.dao.get_active_practices_for_tenant(tenant_id)
            
            return {
                'success': True,
                'practices': practices,
                'total_practices': len(practices)
            }
            
        except Exception as e:
            logger.error(f"Service: Error getting active practices: {str(e)}")
            raise Exception(f"Failed to get active practices: {str(e)}")

    def fix_assignment_rule_sequence(self, tenant_id):
        """
        Utility method to fix sequence issues with assignment rules
        """
        try:
            logger.info(f"Service: Fixing assignment rule sequence for tenant {tenant_id}")
            result = self.dao.reset_assignment_rule_sequence()
            if result:
                logger.info("Service: Assignment rule sequence fixed successfully")
            else:
                logger.warning("Service: Failed to fix assignment rule sequence")
            return result
        except Exception as e:
            logger.error(f"Service: Error fixing assignment rule sequence: {str(e)}")
            raise Exception(f"Failed to fix assignment rule sequence: {str(e)}")