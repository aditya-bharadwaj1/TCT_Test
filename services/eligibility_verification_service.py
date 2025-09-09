from dao.eligibility_verification_dao import EligibilityVerificationDAO
from datetime import datetime, timezone, timedelta
import logging
from models.eligibility_verification import EligibilityVerification
from dao.spreadsheet_processing_dao import SpreadsheetProcessingDAO
from dao.employee_dao import EmployeeDAO
from models import db

logger = logging.getLogger(__name__)


class EligibilityVerificationService:
    def __init__(self):
        self.dao = EligibilityVerificationDAO()
        self.spreadsheet_processing_dao = SpreadsheetProcessingDAO()
        self.employee_dao = EmployeeDAO()

    def get_verifications(
        self,
        tenant_id,
        current_user,
        practice_id=None,
        status_filter=None,
        search_term=None,
        page=1,
        per_page=50,
        sort_by="verificationid",
        sort_order="asc",
    ):
        """
        Get eligibility verifications with role-based access control
        """
        try:
            logger.info(
                f"Service: Getting verifications for tenant {tenant_id}, user: {current_user.username}, role: {current_user.user_role}"
            )

            # Validate inputs
            page = max(1, int(page)) if page else 1
            per_page = min(100, max(1, int(per_page))) if per_page else 50

            # Get data from DAO with role-based filtering
            result = self.dao.get_verifications_with_details(
                tenant_id=tenant_id,
                current_user=current_user,  # NEW: Pass current_user
                practice_id=practice_id,
                status_filter=status_filter,
                search_term=search_term,
                page=page,
                per_page=per_page,
                sort_by=sort_by,
                sort_order=sort_order,
            )

            # Format data for frontend
            formatted_verifications = []
            for row in result["verifications"]:
                formatted_data = self._format_verification_row(row)
                formatted_verifications.append(formatted_data)

            logger.info(
                f"Service: Returning {len(formatted_verifications)} formatted verifications for user {current_user.username}"
            )

            return {
                "verifications": formatted_verifications,
                "pagination": {
                    "total_count": result["total_count"],
                    "page": result["page"],
                    "per_page": result["per_page"],
                    "total_pages": result["total_pages"],
                },
            }

        except Exception as e:
            logger.error(f"Service error getting verifications: {str(e)}")
            raise Exception(f"Failed to retrieve verifications: {str(e)}")

    def get_verification_by_id(self, verification_id, tenant_id, current_user):
        """
        Get a specific verification by ID with role-based access control
        """
        try:
            logger.info(
                f"Service: Getting verification {verification_id} for tenant {tenant_id}, user: {current_user.username}"
            )

            # Validate inputs
            if not verification_id or not tenant_id:
                raise ValueError("Verification ID and Tenant ID are required")

            # Get data from DAO with role-based filtering
            row = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )

            if not row:
                logger.warning(
                    f"Verification {verification_id} not found or access denied for user {current_user.username}"
                )
                return None

            # Format data for frontend
            formatted_data = self._format_verification_row(row)

            logger.info(f"Service: Returning formatted verification {verification_id}")
            return formatted_data

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(
                f"Service error getting verification {verification_id}: {str(e)}"
            )
            raise Exception(f"Failed to retrieve verification: {str(e)}")

    # def get_verification_form_structure(self, verification_id, tenant_id, current_user):
    #     """
    #     Get dynamic form structure with role-based access control
    #     """
    #     try:
    #         logger.info(f"Service: Getting form structure for verification {verification_id}")

    #         # Get verification details with access control
    #         verification = self.dao.get_verification_by_id(verification_id, tenant_id, current_user)
    #         if not verification:
    #             raise ValueError("Verification not found or access denied")

    #         # Rest of the method remains the same...
    #         verification_data = self._format_verification_row(verification)
    #         practice_id = verification_data['practiceid']

    #         # Get practice-specific fields
    #         fields = self.dao.get_practice_verification_fields(practice_id, tenant_id)

    #         # Get current field values
    #         current_values = self.dao.get_verification_values(verification_id, tenant_id)

    #         # Get practice info
    #         practice = self.dao.get_practice_info(practice_id, tenant_id)

    #         # Organize fields by section
    #         sections = self._organize_fields_by_section(fields, current_values)

    #         logger.info(f"Service: Form structure prepared with {len(sections)} sections")

    #         return {
    #             'verification': verification_data,
    #             'insurance_providers': [
    #                 {
    #                     'id': 2,
    #                     'name': 'Cigna',
    #                     'memberID': '',
    #                     'groupNumber': '',
    #                     'planType': ''
    #                 }
    #             ],
    #             'practice': {
    #                 'practiceid': practice.practiceid if practice else practice_id,
    #                 'practicename': practice.practicename if practice else 'Unknown Practice',
    #                 'address': practice.address if practice else '',
    #                 'city': practice.city if practice else '',
    #                 'state': practice.state if practice else '',
    #                 'contactperson': practice.contactperson if practice else '',
    #                 'contactphone': practice.contactphone if practice else '',
    #                 'contactemail': practice.contactemail if practice else ''
    #             },
    #             'sections': sections,
    #             'field_count': len(fields),
    #             'values_count': len(current_values)
    #         }

    #     except ValueError as e:
    #         logger.warning(f"Service validation error: {str(e)}")
    #         raise e
    #     except Exception as e:
    #         logger.error(f"Service error getting form structure: {str(e)}")
    #         raise Exception(f"Failed to retrieve form structure: {str(e)}")

    def get_practices(self, tenant_id):
        """
        Get all practices for a tenant
        """
        try:
            logger.info(f"Service: Getting practices for tenant {tenant_id}")

            practices = self.dao.get_practices_for_tenant(tenant_id)

            # Format practices for frontend directly from model attributes
            formatted_practices = []
            for practice in practices:
                formatted_practices.append(
                    {
                        "practiceid": practice.practiceid,
                        "tenantid": practice.tenantid,
                        "practicename": practice.practicename,
                        "address": practice.address,
                        "city": practice.city,
                        "state": practice.state,
                        "zip": practice.zip,
                        "contactperson": practice.contactperson,
                        "contactphone": practice.contactphone,
                        "contactemail": practice.contactemail,
                        "status": practice.status,
                        "createddate": practice.createddate.isoformat()
                        if practice.createddate
                        else None,
                        "lastupdateddate": practice.lastupdateddate.isoformat()
                        if practice.lastupdateddate
                        else None,
                        "createdby": practice.createdby,
                        "lastmodifiedby": practice.lastmodifiedby,
                    }
                )

            logger.info(f"Service: Returning {len(formatted_practices)} practices")
            return formatted_practices

        except Exception as e:
            logger.error(f"Service error getting practices: {str(e)}")
            raise Exception(f"Failed to retrieve practices: {str(e)}")

    def get_verification_statistics(self, tenant_id, practice_id=None):
        """
        Get verification statistics with formatting
        """
        try:
            logger.info(f"Service: Getting statistics for tenant {tenant_id}")

            stats = self.dao.get_verification_statistics(tenant_id, practice_id)

            # Format statistics for frontend
            formatted_stats = {
                "total_verifications": stats["total_verifications"],
                "status_breakdown": stats["status_breakdown"],
                "completion_rate": self._calculate_completion_rate(
                    stats["status_breakdown"]
                ),
                "pending_count": stats["status_breakdown"].get("Pending", 0)
                + stats["status_breakdown"].get("Open", 0),
            }

            logger.info(f"Service: Returning formatted statistics")
            return formatted_stats

        except Exception as e:
            logger.error(f"Service error getting statistics: {str(e)}")
            raise Exception(f"Failed to retrieve statistics: {str(e)}")

    def _format_verification_row(self, row):
        """
        Format a verification row from database for frontend consumption
        """
        try:
            # Handle both SQLAlchemy Row objects and regular tuples
            if hasattr(row, "_asdict"):
                data = row._asdict()
            else:
                # Update the columns list to include current owner fields
                columns = [
                    "verificationid",
                    "tenantid",
                    "patientnum",
                    "practiceid",
                    "summaryfirstname",
                    "summarylastname",
                    "summarydob",
                    "summarycarrier",
                    "summarydeductible",
                    "verificationstatus",
                    "currentstatus",
                    "assignedto",
                    "assignedby",
                    "assigneddate",
                    "createddate",
                    "lastupdateddate",
                    "createdby",
                    "lastmodifiedby",
                    "currentowner",
                    "current_owner_name",
                    "practicename",  # Make sure these are included
                ]
                data = dict(zip(columns, row))

            # Format the data - ADD current owner fields
            formatted = {
                "id": str(data["verificationid"]),
                "evNumber": f"EV{data['verificationid']}",
                "verificationid": data["verificationid"],
                "patientName": self._format_patient_name(
                    data.get("summaryfirstname"), data.get("summarylastname")
                ),
                "practiceName": data.get("practicename") or "Unknown Practice",
                "insuranceProvider": data.get("summarycarrier") or "Unknown Provider",
                "dueDate": self._calculate_due_date(data.get("createddate")),
                "appointmentDate": self._format_date(data.get("createddate")),
                "status": data.get("verificationstatus")
                or data.get("currentstatus")
                or "Pending",
                "verificationstatus": data.get("verificationstatus"),
                "currentstatus": data.get("currentstatus"),
                "summarydeductible": data.get("summarydeductible"),
                "summarydob": self._format_date(data.get("summarydob")),
                "assignedto": data.get("assignedto"),
                "assignedby": data.get("assignedby"),
                "assigneddate": self._format_datetime(data.get("assigneddate")),
                "createddate": self._format_datetime(data.get("createddate")),
                "lastupdateddate": self._format_datetime(data.get("lastupdateddate")),
                "practiceid": data.get("practiceid"),
                "tenantid": data.get("tenantid"),
                # ADD THESE LINES FOR CURRENT OWNER
                "currentowner": data.get("currentowner"),
                "currentowner_name": data.get("current_owner_name") or "Unassigned",
                "current_owner": {
                    "id": data.get("currentowner"),
                    "name": data.get("current_owner_name") or "Unassigned",
                },
            }

            return formatted

        except Exception as e:
            logger.error(f"Error formatting verification row: {str(e)}")
            # Return minimal data if formatting fails
            return {
                "id": str(row[0]) if row else "unknown",
                "evNumber": f"EV{row[0]}" if row else "EV0",
                "patientName": "Unknown Patient",
                "practiceName": "Unknown Practice",
                "insuranceProvider": "Unknown Provider",
                "status": "Unknown",
                "dueDate": None,
                "appointmentDate": None,
                "currentowner_name": "Unassigned",
                "current_owner": {"id": None, "name": "Unassigned"},
            }

    def _format_patient_name(self, first_name, last_name):
        """Format patient name from first and last name"""
        if not first_name and not last_name:
            return "Unknown Patient"

        parts = []
        if first_name:
            parts.append(first_name.strip())
        if last_name:
            parts.append(last_name.strip())

        return " ".join(parts)

    def _format_date(self, date_value):
        """Format date for frontend"""
        if not date_value:
            return None

        try:
            if isinstance(date_value, str):
                # Parse string date
                date_obj = datetime.fromisoformat(date_value.replace("Z", "+00:00"))
            else:
                date_obj = date_value

            return date_obj.strftime("%Y-%m-%d")
        except Exception:
            return None

    def _calculate_due_date(self, created_date, days_to_add=3):
        """Calculate due date by adding specified days to created date"""
        if not created_date:
            return None

        try:
            if isinstance(created_date, str):
                # Parse string date
                date_obj = datetime.fromisoformat(created_date.replace("Z", "+00:00"))
            else:
                date_obj = created_date

            # Add the specified number of days
            due_date = date_obj + timedelta(days=days_to_add)
            return due_date.strftime("%Y-%m-%d")
        except Exception:
            return None

    def _format_datetime(self, datetime_value):
        """Format datetime for frontend"""
        if not datetime_value:
            return None

        try:
            if isinstance(datetime_value, str):
                # Parse string datetime
                dt_obj = datetime.fromisoformat(datetime_value.replace("Z", "+00:00"))
            else:
                dt_obj = datetime_value

            return dt_obj.isoformat()
        except Exception:
            return None

    def _calculate_completion_rate(self, status_breakdown):
        """Calculate completion rate from status breakdown"""
        try:
            total = sum(status_breakdown.values())
            if total == 0:
                return 0

            completed_statuses = ["Closed", "QC Sign Off"]
            completed = sum(
                status_breakdown.get(status, 0) for status in completed_statuses
            )

            return round((completed / total) * 100, 2)
        except Exception:
            return 0

    def save_verification_form_data(
        self, verification_id, tenant_id, form_data, updated_by_user_id, current_user
    ):
        """
        Save form field values with validation - Enhanced to store in SEPARATE COLUMNS
        form_data: dict with practicefieldid as key and field data as value
        """
        try:
            logger.info(
                f"Service: Saving form data for verification {verification_id} in SEPARATE COLUMNS"
            )

            # Validate inputs
            if not verification_id or not tenant_id or not form_data:
                raise ValueError(
                    "Verification ID, Tenant ID, and form data are required"
                )

            if not isinstance(form_data, dict):
                raise ValueError("Form data must be a dictionary")

            # FIXED: Add current_user parameter
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                raise ValueError("Verification not found")

            # Clean and validate form data for SEPARATE COLUMNS storage
            cleaned_data = {}
            for field_id, value in form_data.items():
                # Convert field_id to int if it's a string
                try:
                    field_id_int = int(field_id)
                except (ValueError, TypeError):
                    logger.warning(f"Invalid field ID: {field_id}, skipping")
                    continue

                # Handle both old format (simple string) and new format (object with multiple fields)
                if isinstance(value, dict):
                    # New format: object with multiple field values for SEPARATE COLUMNS
                    cleaned_field_data = {}

                    logger.info(
                        f"Service: Processing field {field_id_int} with data: {value}"
                    )

                    # Handle fieldvalue/description
                    if "fieldvalue" in value:
                        fieldvalue = (
                            str(value["fieldvalue"]).strip()
                            if value["fieldvalue"] is not None
                            else ""
                        )
                        cleaned_field_data["fieldvalue"] = fieldvalue
                        logger.info(f"Service: Cleaned fieldvalue: '{fieldvalue}'")
                    elif "description" in value:
                        fieldvalue = (
                            str(value["description"]).strip()
                            if value["description"] is not None
                            else ""
                        )
                        cleaned_field_data["fieldvalue"] = fieldvalue
                        logger.info(
                            f"Service: Cleaned description as fieldvalue: '{fieldvalue}'"
                        )

                    # Handle coverage percentage for SEPARATE COLUMN
                    if "coveragepercent" in value:
                        try:
                            if value["coveragepercent"] not in [
                                None,
                                "",
                                "null",
                                "undefined",
                            ]:
                                coveragepercent = float(value["coveragepercent"])
                                cleaned_field_data["coveragepercent"] = coveragepercent
                                logger.info(
                                    f"Service: Cleaned coveragepercent: {coveragepercent}"
                                )
                            else:
                                cleaned_field_data["coveragepercent"] = None
                                logger.info(f"Service: Set coveragepercent to None")
                        except (ValueError, TypeError):
                            cleaned_field_data["coveragepercent"] = None
                            logger.warning(
                                f"Service: Invalid coveragepercent value, set to None"
                            )

                    # Handle frequency for SEPARATE COLUMN
                    if "frequency" in value:
                        frequency = (
                            str(value["frequency"]).strip()
                            if value["frequency"] is not None
                            else ""
                        )
                        cleaned_field_data["frequency"] = frequency
                        logger.info(f"Service: Cleaned frequency: '{frequency}'")

                    # Handle age limit for SEPARATE COLUMN
                    if "age_limit" in value:
                        age_limit = (
                            str(value["age_limit"]).strip()
                            if value["age_limit"] is not None
                            else ""
                        )
                        cleaned_field_data["age_limit"] = age_limit
                        logger.info(f"Service: Cleaned age_limit: '{age_limit}'")

                    # Handle deductible for SEPARATE COLUMN
                    if "deductable" in value:
                        deductable = (
                            str(value["deductable"]).strip()
                            if value["deductable"] is not None
                            else ""
                        )
                        cleaned_field_data["deductable"] = deductable
                        logger.info(f"Service: Cleaned deductable: '{deductable}'")

                    # Handle percentage for SEPARATE COLUMN
                    if "percentage" in value:
                        try:
                            if value["percentage"] not in [
                                None,
                                "",
                                "null",
                                "undefined",
                            ]:
                                percentage = float(value["percentage"])
                                cleaned_field_data["percentage"] = percentage
                                logger.info(
                                    f"Service: Cleaned percentage: {percentage}"
                                )
                            else:
                                cleaned_field_data["percentage"] = None
                                logger.info(f"Service: Set percentage to None")
                        except (ValueError, TypeError):
                            cleaned_field_data["percentage"] = None
                            logger.warning(
                                f"Service: Invalid percentage value, set to None"
                            )

                    # Handle history date for SEPARATE COLUMN
                    if "history" in value:
                        if value["history"] and str(value["history"]).strip():
                            # Validate date format
                            try:
                                from datetime import datetime as dt_class

                                dt_class.strptime(
                                    str(value["history"]).strip(), "%Y-%m-%d"
                                )
                                cleaned_field_data["history"] = str(
                                    value["history"]
                                ).strip()
                                logger.info(
                                    f"Service: Cleaned history date: '{cleaned_field_data['history']}'"
                                )
                            except (ValueError, TypeError):
                                cleaned_field_data["history"] = None
                                logger.warning(
                                    f"Service: Invalid date format for history, set to None"
                                )
                        else:
                            cleaned_field_data["history"] = None
                            logger.info(f"Service: Set history to None")

                    cleaned_data[field_id_int] = cleaned_field_data
                    logger.info(
                        f"Service: Final cleaned data for field {field_id_int}: {cleaned_field_data}"
                    )
                else:
                    # Old format: simple string value (backward compatibility)
                    cleaned_value = str(value).strip() if value is not None else ""
                    cleaned_data[field_id_int] = {"fieldvalue": cleaned_value}
                    logger.info(
                        f"Service: Backward compatibility - field {field_id_int} as simple string: '{cleaned_value}'"
                    )

            logger.info(
                f"Service: Cleaned {len(cleaned_data)} field values for SEPARATE COLUMNS storage"
            )

            # Save through DAO - use enhanced method for SEPARATE COLUMNS
            result = self.dao.update_verification_values_enhanced(
                verification_id, tenant_id, cleaned_data, updated_by_user_id
            )

            logger.info(
                f"Service: Form data saved successfully in SEPARATE COLUMNS - {result}"
            )
            return result

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error saving form data: {str(e)}")
            raise Exception(f"Failed to save form data: {str(e)}")

    def update_verification_status(
        self, verification_id, tenant_id, new_status, updated_by_user_id, current_user
    ):
        """
        Update verification status with validation and access control
        """
        try:
            logger.info(
                f"Service: Updating verification {verification_id} status to {new_status}"
            )

            # Validate inputs
            if not verification_id or not tenant_id or not new_status:
                raise ValueError(
                    "Verification ID, Tenant ID, and new status are required"
                )

            # Check if user has access to this verification
            verification_check = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification_check:
                raise ValueError("Verification not found or access denied")

            # Validate status
            valid_statuses = [
                "Open",
                "Status_New",
                "Closed",
                "QC Sign Off",
                "In Progress",
                "Ready For QC",
                "QC Review in Progress",
                "QC Reject",
                "Pending",
            ]
            if new_status not in valid_statuses:
                raise ValueError(
                    f"Invalid status. Must be one of: {', '.join(valid_statuses)}"
                )

            # Update through DAO
            updated_verification = self.dao.update_verification_status(
                verification_id, tenant_id, new_status, updated_by_user_id
            )

            if not updated_verification:
                logger.warning(f"Verification {verification_id} not found for update")
                return None

            logger.info(
                f"Service: Verification {verification_id} status updated successfully"
            )
            return updated_verification

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(
                f"Service error updating verification {verification_id}: {str(e)}"
            )
            raise Exception(f"Failed to update verification: {str(e)}")

    def _organize_fields_by_section(self, fields, current_values):
        """
        Organize fields by section with current values
        MODIFIED: Enhanced to include ADA-specific data for Coverage Details section
        """
        try:
            sections = {}

            for field in fields:
                section_name = field["section"] or "General"

                if section_name not in sections:
                    sections[section_name] = []

                # Get current value for this field
                current_value = current_values.get(field["practicefieldid"], {})

                # Base field data structure
                field_data = {
                    "practicefieldid": field["practicefieldid"],
                    "fieldid": field["fieldid"],
                    "fieldname": field["fieldname"],
                    # 'pdffieldlabel': field['pdffieldlabel'],
                    "datatype": field["datatype"],
                    "fielddescription": field["fielddescription"],
                    "displayorder": field["displayorder"],
                    "current_value": current_value.get("value", ""),
                    "is_manually_entered": current_value.get(
                        "ismanuallyentered", False
                    ),
                    "source": current_value.get("source", ""),
                    "last_updated": self._format_datetime(
                        current_value.get("lastupdateddate")
                    ),
                }

                # ADDED: Include ADA-specific data for Coverage Details section
                if section_name == "Coverage Details":
                    logger.info(f"ðŸ” Coverage Details field: {field['fieldname']}")
                    logger.info(f"ðŸ“Š Current value keys: {current_value.keys()}")
                    logger.info(
                        f"ðŸ“„ additional_data in current_value: {current_value.get('additional_data', 'NOT_FOUND')}"
                    )
                    additional_data_parsed = current_value.get(
                        "additional_data_parsed", {}
                    )
                    logger.info(
                        f"ðŸ“„ additional_data_parsed: {additional_data_parsed}"
                    )
                    field_data.update(
                        {
                            "ada_code": field["fieldname"],  # D0120, D0140, etc.
                            "description": current_value.get(
                                "value", ""
                            ),  # Description from fieldvalue
                            "adacodeid": current_value.get("adacodeid"),
                            "coveragepercent": current_value.get("coveragepercent"),
                            "frequency": current_value.get("frequency", ""),
                            "age_limit": current_value.get("age_limit", ""),
                            "deductable": current_value.get("deductable", ""),
                            "history": current_value.get("history"),
                            "history_text": current_value.get("history_text", ""),
                            "additional_data": current_value.get("additional_data", ""),
                            "lifetime_maximum": current_value.get(
                                "lifetime_maximum", ""
                            ),
                        }
                    )

                sections[section_name].append(field_data)

            # Sort fields within each section by display order
            for section_name, section_fields in sections.items():
                section_fields.sort(key=lambda x: x["displayorder"])

            logger.info(
                f"Service: Organized {len(fields)} fields into {len(sections)} sections"
            )
            return sections

        except Exception as e:
            logger.error(f"Service error organizing fields: {str(e)}")
            raise Exception(f"Failed to organize fields: {str(e)}")

    # def get_verification_form_structure(self, verification_id, tenant_id, current_user):
    #     """
    #     Get dynamic form structure with role-based access control
    #     ENHANCED: Now includes ADA Code Questions section
    #     """
    #     try:
    #         logger.info(f"Service: Getting form structure for verification {verification_id}")

    #         # Get verification details with access control
    #         verification = self.dao.get_verification_by_id(verification_id, tenant_id, current_user)
    #         if not verification:
    #             raise ValueError("Verification not found or access denied")

    #         # Rest of the existing method remains the same...
    #         verification_data = self._format_verification_row(verification)
    #         practice_id = verification_data['practiceid']

    #         # Get practice-specific fields
    #         fields = self.dao.get_practice_verification_fields(practice_id, tenant_id)

    #         # Get current field values
    #         current_values = self.dao.get_verification_values(verification_id, tenant_id)

    #         # Get practice info
    #         practice = self.dao.get_practice_info(practice_id, tenant_id)

    #         # Organize fields by section
    #         sections = self._organize_fields_by_section(fields, current_values)

    #         # NEW: Get practice questions with current responses
    #         practice_questions = self.dao.get_practice_questions_with_responses(verification_id, tenant_id)

    #         # NEW: Add ADA Code Questions section if questions exist
    #         if practice_questions:
    #             sections['ADA Code Questions'] = self._organize_questions_section(practice_questions)
    #             logger.info(f"Service: Added ADA Code Questions section with {len(practice_questions)} questions")

    #         logger.info(f"Service: Form structure prepared with {len(sections)} sections")

    #         return {
    #             'verification': verification_data,
    #             'insurance_providers': [
    #                 {
    #                     'id': 2,
    #                     'name': 'Cigna',
    #                     'memberID': '',
    #                     'groupNumber': '',
    #                     'planType': ''
    #                 }
    #             ],
    #             'practice': {
    #                 'practiceid': practice.practiceid if practice else practice_id,
    #                 'practicename': practice.practicename if practice else 'Unknown Practice',
    #                 'address': practice.address if practice else '',
    #                 'city': practice.city if practice else '',
    #                 'state': practice.state if practice else '',
    #                 'contactperson': practice.contactperson if practice else '',
    #                 'contactphone': practice.contactphone if practice else '',
    #                 'contactemail': practice.contactemail if practice else ''
    #             },
    #             'sections': sections,
    #             'field_count': len(fields),
    #             'values_count': len(current_values),
    #             'questions_count': len(practice_questions)  # NEW: Add questions count
    #         }

    #     except ValueError as e:
    #         logger.warning(f"Service validation error: {str(e)}")
    #         raise e
    #     except Exception as e:
    #         logger.error(f"Service error getting form structure: {str(e)}")
    #         raise Exception(f"Failed to retrieve form structure: {str(e)}")

    # def _organize_questions_section(self, practice_questions):
    #     """
    #     NEW METHOD: Organize practice questions for the ADA Code Questions section
    #     """
    #     try:
    #         organized_questions = []

    #         for question in practice_questions:
    #             question_data = {
    #                 'questionid': question['questionid'],
    #                 'questiontext': question['questiontext'],
    #                 'questionlabel': question['questionlabel'],
    #                 'adacodeid': question['adacodeid'],
    #                 'ada_code': question['ada_code'],
    #                 'current_response': question['current_response'],
    #                 'responseid': question['responseid'],
    #                 'datatype': 'text',  # Questions are text inputs
    #                 'displayorder': question['questionid']  # Use question ID for ordering
    #             }
    #             organized_questions.append(question_data)

    #         # Sort by question ID
    #         organized_questions.sort(key=lambda x: x['questionid'])

    #         logger.info(f"Service: Organized {len(organized_questions)} questions for ADA Code Questions section")
    #         return organized_questions

    #     except Exception as e:
    #         logger.error(f"Service error organizing questions: {str(e)}")
    #         raise Exception(f"Failed to organize questions: {str(e)}")

    # def save_verification_form_data_with_tracking(self, verification_id, tenant_id, field_values, updated_by_user_id, current_user):
    #     """
    #     Save form field values for a verification WITH change tracking
    #     ENHANCED: Now handles both regular fields AND question responses
    #     """
    #     try:
    #         logger.info(f"Service: Saving verification form data with tracking for verification {verification_id}")

    #         # Validate verification exists
    #         verification = self.dao.get_verification_by_id(verification_id, tenant_id, current_user)
    #         if not verification:
    #             logger.warning(f"Service: Verification {verification_id} not found")
    #             return None

    #         # Validate field values
    #         if not field_values or not isinstance(field_values, dict):
    #             raise ValueError("Field values must be a non-empty dictionary")

    #         logger.info(f"Service: Processing {len(field_values)} field values with mixed data types")

    #         # ENHANCED: Separate regular fields from question responses
    #         regular_fields = {}
    #         question_responses = {}

    #         for field_id, value in field_values.items():
    #             if str(field_id).startswith('question'):
    #                 # Extract question ID from field name like "question1" -> 1
    #                 try:
    #                     question_id = int(str(field_id).replace('question', ''))
    #                     question_responses[question_id] = value
    #                     logger.info(f"Service: Identified question response for question {question_id}")
    #                 except (ValueError, TypeError):
    #                     logger.warning(f"Invalid question field ID: {field_id}, skipping")
    #                     continue
    #             else:
    #                 # Regular field - process as before
    #                 try:
    #                     field_id_int = int(field_id)
    #                 except (ValueError, TypeError):
    #                     logger.warning(f"Invalid field ID: {field_id}, skipping")
    #                     continue

    #                 if isinstance(value, dict):
    #                     # Complex object (Coverage Details) - keep as is
    #                     regular_fields[field_id_int] = value
    #                     logger.info(f"Service: Processing complex object for field {field_id_int}")
    #                 else:
    #                     # Simple string (regular fields) - convert to expected format
    #                     regular_fields[field_id_int] = {
    #                         'fieldvalue': str(value).strip() if value is not None else ""
    #                     }
    #                     logger.info(f"Service: Processing simple string for field {field_id_int}: '{value}'")

    #         # Save regular fields if any
    #         result = {'success': True, 'fields_updated': 0, 'fields_created': 0, 'changes_logged': 0, 'questions_updated': 0, 'questions_created': 0}

    #         if regular_fields:
    #             field_result = self.dao.update_verification_values_with_tracking(
    #                 verification_id=verification_id,
    #                 tenant_id=tenant_id,
    #                 field_values=regular_fields,
    #                 updated_by_user_id=updated_by_user_id
    #             )
    #             result.update({
    #                 'fields_updated': field_result.get('updated', 0),
    #                 'fields_created': field_result.get('created', 0),
    #                 'changes_logged': field_result.get('changelog_entries', 0)
    #             })

    #         # NEW: Save question responses if any
    #         if question_responses:
    #             question_updated_count = 0
    #             question_created_count = 0

    #             for question_id, response_text in question_responses.items():
    #                 try:
    #                     response_obj, action = self.dao.update_question_response(
    #                         verification_id=verification_id,
    #                         tenant_id=tenant_id,
    #                         question_id=question_id,
    #                         response_text=str(response_text).strip() if response_text is not None else "",
    #                         updated_by_user_id=updated_by_user_id
    #                     )

    #                     if action == 'updated':
    #                         question_updated_count += 1
    #                     elif action == 'created':
    #                         question_created_count += 1

    #                 except Exception as e:
    #                     logger.error(f"Service: Error saving question response {question_id}: {str(e)}")
    #                     continue

    #             result.update({
    #                 'questions_updated': question_updated_count,
    #                 'questions_created': question_created_count
    #             })

    #             logger.info(f"Service: Saved {question_updated_count + question_created_count} question responses")

    #         # Commit all changes
    #         db.session.commit()

    #         # Update verification timestamp
    #         verification_obj = EligibilityVerification.query.filter_by(
    #             verificationid=verification_id,
    #             tenantid=tenant_id
    #         ).first()

    #         if verification_obj:
    #             verification_obj.lastmodifiedby = updated_by_user_id
    #             verification_obj.lastupdateddate = datetime.now(timezone.utc)
    #             db.session.commit()

    #         total_changes = result['changes_logged'] + result['questions_updated'] + result['questions_created']
    #         logger.info(f"Service: Form data saved WITH CHANGE TRACKING - {total_changes} total changes")

    #         return {
    #             'success': True,
    #             'verification_id': verification_id,
    #             'fields_updated': result['fields_updated'],
    #             'fields_created': result['fields_created'],
    #             'questions_updated': result['questions_updated'],
    #             'questions_created': result['questions_created'],
    #             'changes_logged': result['changes_logged'],
    #             'total_fields': len(regular_fields),
    #             'total_questions': len(question_responses)
    #         }

    #     except ValueError as e:
    #         logger.warning(f"Service: Validation error saving form data: {str(e)}")
    #         raise e
    #     except Exception as e:
    #         logger.error(f"Service: Error saving form data with enhanced tracking: {str(e)}")
    #         db.session.rollback()
    #         raise Exception(f"Failed to save form data: {str(e)}")
    # Update these methods in eligibility_verification_service.py

    def get_verification_form_structure(self, verification_id, tenant_id, current_user):
        """
        Get dynamic form structure with role-based access control
        ENHANCED: Now includes separated ADA Code Questions and Generic Questions sections
        """
        try:
            logger.info(
                f"Service: Getting form structure for verification {verification_id}"
            )

            # Get verification details with access control
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                raise ValueError("Verification not found or access denied")

            # Rest of the existing method remains the same...
            verification_data = self._format_verification_row(verification)
            practice_id = verification_data["practiceid"]

            # Get practice-specific fields
            fields = self.dao.get_practice_verification_fields(practice_id, tenant_id)

            # Get current field values
            current_values = self.dao.get_verification_values(
                verification_id, tenant_id
            )

            # Get practice info
            practice = self.dao.get_practice_info(practice_id, tenant_id)

            # Organize fields by section
            sections = self._organize_fields_by_section(fields, current_values)

            # ENHANCED: Get practice questions separated by type
            questions_data = self.dao.get_practice_questions_with_responses(
                verification_id, tenant_id
            )

            # Add ADA Code Questions section if questions exist
            if questions_data["ada_questions"]:
                sections["ADA Code Questions"] = self._organize_questions_section(
                    questions_data["ada_questions"], "ada"
                )
                logger.info(
                    f"Service: Added ADA Code Questions section with {len(questions_data['ada_questions'])} questions"
                )

            # Add Generic Questions section if questions exist
            if questions_data["generic_questions"]:
                sections["Generic Questions"] = self._organize_questions_section(
                    questions_data["generic_questions"], "generic"
                )
                logger.info(
                    f"Service: Added Generic Questions section with {len(questions_data['generic_questions'])} questions"
                )

            logger.info(
                f"Service: Form structure prepared with {len(sections)} sections"
            )

            return {
                "verification": verification_data,
                "insurance_providers": [
                    {
                        "id": 2,
                        "name": "Cigna",
                        "memberID": "",
                        "groupNumber": "",
                        "planType": "",
                    }
                ],
                "practice": {
                    "practiceid": practice.practiceid if practice else practice_id,
                    "practicename": practice.practicename
                    if practice
                    else "Unknown Practice",
                    "address": practice.address if practice else "",
                    "city": practice.city if practice else "",
                    "state": practice.state if practice else "",
                    "contactperson": practice.contactperson if practice else "",
                    "contactphone": practice.contactphone if practice else "",
                    "contactemail": practice.contactemail if practice else "",
                },
                "sections": sections,
                "field_count": len(fields),
                "values_count": len(current_values),
                "ada_questions_count": len(questions_data["ada_questions"]),
                "generic_questions_count": len(questions_data["generic_questions"]),
            }

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error getting form structure: {str(e)}")
            raise Exception(f"Failed to retrieve form structure: {str(e)}")

    def _organize_questions_section(self, questions, section_type):
        """
        ENHANCED: Organize practice questions for both ADA Code Questions and Generic Questions sections
        Now includes source information
        """
        try:
            organized_questions = []

            for question in questions:
                question_data = {
                    "questionid": question["questionid"],
                    "questiontext": question["questiontext"],
                    "questionlabel": question["questionlabel"],
                    "practicefieldid": question["practicefieldid"],
                    "adacodeid": question["adacodeid"],
                    "ada_code": question["ada_code"],
                    "current_response": question["current_response"],
                    "responseid": question["responseid"],
                    "source": question["source"],  # NEW: Include source
                    "datatype": "textarea",
                    "displayorder": question["questionid"],
                    "section_type": section_type,
                }
                organized_questions.append(question_data)

            # Sort by question ID
            organized_questions.sort(key=lambda x: x["questionid"])

            logger.info(
                f"Service: Organized {len(organized_questions)} questions for {section_type} section with source info"
            )
            return organized_questions

        except Exception as e:
            logger.error(f"Service error organizing questions: {str(e)}")
            raise Exception(f"Failed to organize questions: {str(e)}")

    # def _organize_questions_section(self, questions, section_type):
    #     """
    #     ENHANCED: Organize practice questions for both ADA Code Questions and Generic Questions sections
    #     """
    #     try:
    #         organized_questions = []

    #         for question in questions:
    #             question_data = {
    #                 'questionid': question['questionid'],
    #                 'questiontext': question['questiontext'],
    #                 'questionlabel': question['questionlabel'],
    #                 'practicefieldid': question['practicefieldid'],
    #                 'adacodeid': question['adacodeid'],
    #                 'ada_code': question['ada_code'],
    #                 'current_response': question['current_response'],
    #                 'responseid': question['responseid'],
    #                 'datatype': 'textarea',  # Questions are textarea inputs
    #                 'displayorder': question['questionid'],  # Use question ID for ordering
    #                 'section_type': section_type  # 'ada' or 'generic'
    #             }
    #             organized_questions.append(question_data)

    #         # Sort by question ID
    #         organized_questions.sort(key=lambda x: x['questionid'])

    #         logger.info(f"Service: Organized {len(organized_questions)} questions for {section_type} section")
    #         return organized_questions

    #     except Exception as e:
    #         logger.error(f"Service error organizing questions: {str(e)}")
    #         raise Exception(f"Failed to organize questions: {str(e)}")

    def save_verification_form_data_with_tracking(
        self, verification_id, tenant_id, field_values, updated_by_user_id, current_user
    ):
        """
        Save form field values for a verification WITH change tracking
        ENHANCED: Now handles regular fields AND question responses with unified tracking
        """
        try:
            logger.info(
                f"Service: Saving verification form data with enhanced tracking for verification {verification_id}"
            )

            # Validate verification exists
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                logger.warning(f"Service: Verification {verification_id} not found")
                return None

            # Validate field values
            if not field_values or not isinstance(field_values, dict):
                raise ValueError("Field values must be a non-empty dictionary")

            logger.info(
                f"Service: Processing {len(field_values)} field values including questions"
            )

            # Use enhanced DAO method that handles both fields and questions
            result = self.dao.update_verification_values_with_tracking(
                verification_id=verification_id,
                tenant_id=tenant_id,
                field_values=field_values,
                updated_by_user_id=updated_by_user_id,
            )

            # Update verification timestamp
            verification_obj = EligibilityVerification.query.filter_by(
                verificationid=verification_id, tenantid=tenant_id
            ).first()

            if verification_obj:
                verification_obj.lastmodifiedby = updated_by_user_id
                verification_obj.lastupdateddate = datetime.now(timezone.utc)
                db.session.commit()

            total_changes = result["changelog_entries"]
            total_items = (
                result["updated"]
                + result["created"]
                + result["question_updated"]
                + result["question_created"]
            )

            logger.info(
                f"Service: Enhanced form data saved - {total_changes} changes tracked across {total_items} items"
            )

            return {
                "success": True,
                "verification_id": verification_id,
                "fields_updated": result["updated"],
                "fields_created": result["created"],
                "questions_updated": result["question_updated"],
                "questions_created": result["question_created"],
                "changes_logged": result["changelog_entries"],
                "total_fields": result["total"],
            }

        except ValueError as e:
            logger.warning(f"Service: Validation error saving form data: {str(e)}")
            raise e
        except Exception as e:
            logger.error(
                f"Service: Error saving form data with enhanced tracking: {str(e)}"
            )
            db.session.rollback()
            raise Exception(f"Failed to save form data: {str(e)}")

    def get_field_change_history(
        self,
        verification_id,
        tenant_id,
        current_user,
        practicefield_id=None,
        question_id=None,
    ):
        """
        FIXED: Get change history for specific field or question
        """
        try:
            logger.info(
                f"Service: Getting change history for verification {verification_id}, field {practicefield_id}, question {question_id}"
            )

            # Validate verification exists with access control
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                raise ValueError("Verification not found or access denied")

            # Get field change history
            change_history = self.dao.get_field_change_history(
                verification_id=verification_id,
                tenant_id=tenant_id,
                practicefield_id=practicefield_id,
                question_id=question_id,  # NEW: Pass question_id
            )

            history_type = (
                "question" if question_id else ("field" if practicefield_id else "all")
            )
            logger.info(
                f"Service: Retrieved {len(change_history)} {history_type} change history entries"
            )

            return {
                "change_history": change_history,
                "total_changes": len(change_history),
                "field_id": practicefield_id,
                "question_id": question_id,
                "history_type": history_type,
            }

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error getting field change history: {str(e)}")
            raise Exception(f"Failed to retrieve change history: {str(e)}")

    # Add these comment-related methods to your existing eligibility_verification_service.py

    # def add_field_comment(self, verification_id, field_id, comment, user_id, tenant_id, current_user=None, comment_field=None):
    #     """
    #     FIXED: Add a comment to a specific field - handles questions and regular fields
    #     """
    #     try:
    #         logger.info(f"Service: Adding comment to verification {verification_id}, field {field_id}")

    #         # Business validation
    #         if not comment or not comment.strip():
    #             return {
    #                 'success': False,
    #                 'error': 'Comment cannot be empty',
    #                 'message': 'Please provide a valid comment'
    #             }

    #         # Verify verification exists and user has access
    #         verification = self.dao.get_verification_by_id(verification_id, tenant_id, current_user)
    #         if not verification:
    #             return {
    #                 'success': False,
    #                 'error': 'Verification not found',
    #                 'message': 'The specified verification record does not exist or you do not have access'
    #             }

    #         # Check user permissions
    #         if not self._can_user_comment(current_user, verification_id):
    #             return {
    #                 'success': False,
    #                 'error': 'Access denied',
    #                 'message': 'You do not have permission to comment on this field'
    #             }

    #         # FIXED: Get current field value with proper question handling
    #         current_value = self._get_current_field_value(verification_id, field_id)

    #         # Save the comment through DAO
    #         changelog_entry = self.dao.save_field_comment(
    #             verification_id=verification_id,
    #             field_id=field_id,
    #             comment=comment.strip(),
    #             user_id=user_id,
    #             tenant_id=tenant_id,
    #             current_field_value=current_value,
    #             comment_field=comment_field
    #         )

    #         if changelog_entry:
    #             logger.info(f"Service: Comment added successfully: {changelog_entry.trackerid}")
    #             return {
    #                 'success': True,
    #                 'tracker_id': changelog_entry.trackerid,
    #                 'message': 'Comment added successfully'
    #             }
    #         else:
    #             return {
    #                 'success': False,
    #                 'error': 'Failed to save comment',
    #                 'message': 'Unable to save comment to database'
    #             }

    #     except Exception as e:
    #         logger.error(f"Service error adding field comment: {str(e)}")
    #         return {
    #             'success': False,
    #             'error': str(e),
    #             'message': 'Failed to add comment'
    #         }

    # def get_verification_comments(self, verification_id, tenant_id, field_id=None, current_user=None):
    #     """
    #     Get comments for verification with access control

    #     Args:
    #         verification_id (int): ID of the verification record
    #         tenant_id (int): Tenant ID for access control
    #         field_id (str or int, optional): Specific field ID (can be "123" or "123_description")
    #         current_user: Current user object for access control

    #     Returns:
    #         dict: Result with comments data
    #     """
    #     try:
    #         # Verify access
    #         if not self._can_user_view_comments(current_user, verification_id, tenant_id):
    #             return {
    #                 'success': False,
    #                 'error': 'Access denied',
    #                 'message': 'You do not have permission to view comments for this verification'
    #             }

    #         comments = self.dao.get_field_comments(verification_id, field_id)

    #         return {
    #             'success': True,
    #             'comments': comments,
    #             'verification_id': verification_id,
    #             'field_id': field_id,
    #             'total_comments': len(comments)
    #         }

    #     except Exception as e:
    #         logger.error(f"Service error retrieving comments: {str(e)}")
    #         return {
    #             'success': False,
    #             'error': str(e),
    #             'message': 'Failed to retrieve comments'
    #         }

    # def update_comment(self, tracker_id, new_comment, user_id, current_user=None):
    #     """
    #     Update an existing comment with validation

    #     Args:
    #         tracker_id (int): ID of the changelog entry
    #         new_comment (str): Updated comment text
    #         user_id (int): ID of the user updating
    #         current_user: Current user object for validation

    #     Returns:
    #         dict: Result with success status
    #     """
    #     try:
    #         # Validation
    #         if not new_comment or not new_comment.strip():
    #             return {
    #                 'success': False,
    #                 'error': 'Comment cannot be empty',
    #                 'message': 'Please provide a valid comment'
    #             }

    #         # Check if user can edit this comment
    #         if not self._can_user_edit_comment(current_user, tracker_id):
    #             return {
    #                 'success': False,
    #                 'error': 'Access denied',
    #                 'message': 'You can only edit your own comments'
    #             }

    #         changelog_entry = self.dao.update_field_comment(tracker_id, new_comment.strip(), user_id)

    #         if changelog_entry:
    #             logger.info(f"Service: Comment updated successfully by user {user_id}")
    #             return {
    #                 'success': True,
    #                 'message': 'Comment updated successfully'
    #             }
    #         else:
    #             return {
    #                 'success': False,
    #                 'error': 'Comment not found',
    #                 'message': 'The specified comment does not exist'
    #             }

    #     except Exception as e:
    #         logger.error(f"Service error updating comment: {str(e)}")
    #         return {
    #             'success': False,
    #             'error': str(e),
    #             'message': 'Failed to update comment'
    #         }

    # def delete_comment(self, tracker_id, user_id, current_user=None):
    #     """
    #     Delete a comment with validation

    #     Args:
    #         tracker_id (int): ID of the changelog entry
    #         user_id (int): ID of the user deleting
    #         current_user: Current user object for validation

    #     Returns:
    #         dict: Result with success status
    #     """
    #     try:
    #         # Check permissions
    #         if not self._can_user_delete_comment(current_user, tracker_id):
    #             return {
    #                 'success': False,
    #                 'error': 'Access denied',
    #                 'message': 'You can only delete your own comments or you need admin privileges'
    #             }

    #         changelog_entry = self.dao.delete_field_comment(tracker_id, user_id)

    #         if changelog_entry:
    #             logger.info(f"Service: Comment deleted successfully by user {user_id}")
    #             return {
    #                 'success': True,
    #                 'message': 'Comment deleted successfully'
    #             }
    #         else:
    #             return {
    #                 'success': False,
    #                 'error': 'Comment not found',
    #                 'message': 'The specified comment does not exist'
    #             }

    #     except Exception as e:
    #         logger.error(f"Service error deleting comment: {str(e)}")
    #         return {
    #             'success': False,
    #             'error': str(e),
    #             'message': 'Failed to delete comment'
    #         }

    # # Private helper methods for comment functionality
    # def _can_user_comment(self, current_user, verification_id):
    #     """Check if user can add comments"""
    #     if not current_user:
    #         return False

    #     # Allow these roles to comment
    #     allowed_roles = ['admin', 'Day Shift Executive', 'Night Shift Executive', 'Quality Control', 'Day Shift Lead', 'Night Shift Lead']
    #     return current_user.user_role in allowed_roles

    # def _can_user_view_comments(self, current_user, verification_id, tenant_id):
    #     """Check if user can view comments"""
    #     if not current_user:
    #         return False

    #     # Basic tenant check
    #     if current_user.tenant_id != tenant_id:
    #         return False

    #     return True

    # def _can_user_edit_comment(self, current_user, tracker_id):
    #     """Check if user can edit specific comment"""
    #     if not current_user:
    #         return False

    #     # Get the comment to check ownership
    #     comment_info = self.dao.get_comment_by_tracker_id(tracker_id)
    #     if not comment_info:
    #         return False

    #     # Users can edit their own comments, admins can edit any
    #     return (comment_info['changedby'] == current_user.user_id or
    #             current_user.user_role == 'admin')

    # def _can_user_delete_comment(self, current_user, tracker_id):
    #     """Check if user can delete specific comment"""
    #     return self._can_user_edit_comment(current_user, tracker_id)
    # Updated service methods for eligibility_verification_service.py
    # Add these missing helper methods to your eligibility_verification_service.py
    # Add them at the end of your service class

    def _can_user_comment(self, current_user, verification_id):
        """Check if user can add comments"""
        if not current_user:
            return False

        # Allow these roles to comment
        allowed_roles = [
            "admin",
            "Day Shift Executive",
            "Night Shift Executive",
            "Quality Control",
            "Day Shift lead",
            "Night Shift Lead",
        ]
        user_role = getattr(current_user, "user_role", None) or getattr(
            current_user, "role_name", None
        )

        logger.info(
            f"Checking comment permissions for user: {current_user.username}, role: {user_role}"
        )
        return user_role in allowed_roles

    def _can_user_view_comments(self, current_user, verification_id, tenant_id):
        """Check if user can view comments"""
        if not current_user:
            return False

        # Basic tenant check
        user_tenant_id = getattr(current_user, "tenant_id", None) or getattr(
            current_user, "tenantid", None
        )
        if user_tenant_id != tenant_id:
            logger.warning(
                f"Tenant mismatch: user tenant {user_tenant_id} vs required {tenant_id}"
            )
            return False

        logger.info(f"Comment view access granted for user: {current_user.username}")
        return True

    def _can_user_edit_comment(self, current_user, comment_id):
        """Check if user can edit specific comment using new comments table"""
        if not current_user:
            return False

        # Get the comment to check ownership
        comment_info = self.dao.get_comment_by_id(comment_id)
        if not comment_info:
            logger.warning(f"Comment {comment_id} not found for edit permission check")
            return False

        user_role = getattr(current_user, "user_role", None) or getattr(
            current_user, "role_name", None
        )
        user_id = getattr(current_user, "user_id", None)

        # Users can edit their own comments, admins can edit any
        can_edit = comment_info["created_by"] == user_id or user_role == "admin"

        logger.info(
            f"Edit permission for comment {comment_id}: {can_edit} (user: {user_id}, comment owner: {comment_info['created_by']}, role: {user_role})"
        )
        return can_edit

    def _can_user_delete_comment(self, current_user, comment_id):
        """Check if user can delete specific comment using new comments table"""
        return self._can_user_edit_comment(current_user, comment_id)

    def _get_current_field_value(self, verification_id, field_id):
        """FIXED: Get current value of a field for context - handles questions with correct field names"""
        try:
            # Handle question responses
            if str(field_id).startswith("question"):
                try:
                    from models.eligibility_verification_questions_response import (
                        EligibilityVerificationQuestionResponse,
                    )

                    question_id = int(str(field_id).replace("question", ""))

                    # FIXED: Use correct field names
                    response = EligibilityVerificationQuestionResponse.query.filter_by(
                        questionid=question_id,
                        verificationid=verification_id,  # FIXED: Use verificationid not verification_id
                    ).first()

                    return response.responsetext if response else ""
                except Exception as e:
                    logger.warning(f"Could not get question response: {str(e)}")
                    return ""

            # Extract actual field ID from sub-field IDs like "36_description" â†’ 36
            actual_field_id = field_id
            if "_" in str(field_id):
                parts = str(field_id).split("_", 1)
                if len(parts) == 2:
                    try:
                        actual_field_id = int(parts[0])
                    except ValueError:
                        logger.error(f"Invalid field ID format: {field_id}")
                        return ""
            else:
                try:
                    actual_field_id = int(field_id)
                except ValueError:
                    logger.error(f"Cannot convert field_id to integer: {field_id}")
                    return ""

            # Use actual_field_id (integer) in database queries
            from models.eligibility_verification_values import (
                EligibilityVerificationValues,
            )

            field_value = EligibilityVerificationValues.query.filter_by(
                practicefieldid=actual_field_id,
                eligibility_verification_insplanid=verification_id,
            ).first()

            return field_value.fieldvalue if field_value else ""

        except Exception as e:
            logger.error(f"Service error getting current field value: {str(e)}")
            return ""

    # ALSO ADD: Update your existing comment service methods to fix any attribute access issues
    def add_field_comment(
        self,
        verification_id,
        field_id,
        comment,
        user_id,
        tenant_id,
        current_user=None,
        comment_field=None,
    ):
        """
        Add a comment to a specific field using the new comments table
        """
        try:
            logger.info(
                f"Service: Adding comment to verification {verification_id}, field {field_id}"
            )

            # Business validation
            if not comment or not comment.strip():
                return {
                    "success": False,
                    "error": "Comment cannot be empty",
                    "message": "Please provide a valid comment",
                }

            # Verify verification exists and user has access
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                return {
                    "success": False,
                    "error": "Verification not found",
                    "message": "The specified verification record does not exist or you do not have access",
                }

            # Check user permissions
            if not self._can_user_comment(current_user, verification_id):
                return {
                    "success": False,
                    "error": "Access denied",
                    "message": "You do not have permission to comment on this field",
                }

            # Get current field value with proper question handling
            current_value = self._get_current_field_value(verification_id, field_id)

            # Save the comment through DAO
            comment_record = self.dao.save_field_comment(
                verification_id=verification_id,
                field_id=field_id,
                comment=comment.strip(),
                user_id=user_id,
                tenant_id=tenant_id,
                current_field_value=current_value,
                comment_field=comment_field,
            )

            if comment_record:
                logger.info(
                    f"Service: Comment added successfully: {comment_record.comment_id}"
                )
                return {
                    "success": True,
                    "comment_id": comment_record.comment_id,
                    "message": "Comment added successfully",
                }
            else:
                return {
                    "success": False,
                    "error": "Failed to save comment",
                    "message": "Unable to save comment to database",
                }

        except Exception as e:
            logger.error(f"Service error adding field comment: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to add comment",
            }

    def get_verification_comments(
        self, verification_id, tenant_id, field_id=None, current_user=None
    ):
        """
        Get comments for verification with access control using new comments table
        """
        try:
            # Verify access
            if not self._can_user_view_comments(
                current_user, verification_id, tenant_id
            ):
                return {
                    "success": False,
                    "error": "Access denied",
                    "message": "You do not have permission to view comments for this verification",
                }

            comments = self.dao.get_field_comments(verification_id, field_id)

            return {
                "success": True,
                "comments": comments,
                "verification_id": verification_id,
                "field_id": field_id,
                "total_comments": len(comments),
            }

        except Exception as e:
            logger.error(f"Service error retrieving comments: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to retrieve comments",
            }

    def update_comment(self, comment_id, new_comment, user_id, current_user=None):
        """
        Update an existing comment with validation using new comments table
        """
        try:
            # Validation
            if not new_comment or not new_comment.strip():
                return {
                    "success": False,
                    "error": "Comment cannot be empty",
                    "message": "Please provide a valid comment",
                }

            # Check if user can edit this comment
            if not self._can_user_edit_comment(current_user, comment_id):
                return {
                    "success": False,
                    "error": "Access denied",
                    "message": "You can only edit your own comments",
                }

            comment_record = self.dao.update_field_comment(
                comment_id, new_comment.strip(), user_id
            )

            if comment_record:
                logger.info(f"Service: Comment updated successfully by user {user_id}")
                return {"success": True, "message": "Comment updated successfully"}
            else:
                return {
                    "success": False,
                    "error": "Comment not found",
                    "message": "The specified comment does not exist",
                }

        except Exception as e:
            logger.error(f"Service error updating comment: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to update comment",
            }

    def delete_comment(self, comment_id, user_id, current_user=None):
        """
        Delete a comment with validation using new comments table
        """
        try:
            # Check permissions
            if not self._can_user_delete_comment(current_user, comment_id):
                return {
                    "success": False,
                    "error": "Access denied",
                    "message": "You can only delete your own comments or you need admin privileges",
                }

            result = self.dao.delete_field_comment(comment_id, user_id)

            if result:
                logger.info(f"Service: Comment deleted successfully by user {user_id}")
                return {"success": True, "message": "Comment deleted successfully"}
            else:
                return {
                    "success": False,
                    "error": "Comment not found",
                    "message": "The specified comment does not exist",
                }

        except Exception as e:
            logger.error(f"Service error deleting comment: {str(e)}")
            return {
                "success": False,
                "error": str(e),
                "message": "Failed to delete comment",
            }

    # Add these methods to your eligibility_verification_service.py

    def get_assignment_history(self, verification_id, tenant_id, current_user):
        """
        Get assignment history for a verification with access control
        """
        try:
            logger.info(
                f"Service: Getting assignment history for verification {verification_id}"
            )

            # Validate inputs
            if not verification_id or not tenant_id:
                raise ValueError("Verification ID and Tenant ID are required")

            # Check if verification exists and user has access
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                raise ValueError("Verification not found or access denied")

            # Get assignment history from DAO
            assignment_history = self.dao.get_assignment_history(
                verification_id, tenant_id
            )

            logger.info(
                f"Service: Retrieved {len(assignment_history)} assignment history entries"
            )

            return {
                "assignment_history": assignment_history,
                "total_assignments": len(assignment_history),
                "verification_id": verification_id,
            }

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error getting assignment history: {str(e)}")
            raise Exception(f"Failed to retrieve assignment history: {str(e)}")

    def qc_reject_and_reassign(
        self, verification_id, tenant_id, assigned_to_emp_id, current_user
    ):
        """
        QC Reject a verification and reassign to another user with validation
        """
        try:
            logger.info(f"Service: QC Rejecting verification {verification_id}")

            # Validate inputs
            if not verification_id or not tenant_id or not assigned_to_emp_id:
                raise ValueError(
                    "Verification ID, Tenant ID, and assigned employee ID are required"
                )

            # Check if user is QC
            if current_user.user_role != "Quality Control":
                raise ValueError("Only Quality Control users can reject records")

            # Check if verification exists and user has access
            verification = self.dao.get_verification_by_id(
                verification_id, tenant_id, current_user
            )
            if not verification:
                raise ValueError("Verification not found or access denied")

            # Get assigning employee (current QC user's employee record)
            assigning_employee = self.dao.get_employee_by_user_id(
                current_user.user_id, tenant_id
            )
            assigned_by_emp_id = (
                assigning_employee.emp_id
                if assigning_employee
                else current_user.user_id
            )

            # Perform QC reject and reassign through DAO
            result = self.dao.qc_reject_and_reassign(
                verification_id=verification_id,
                tenant_id=tenant_id,
                assigned_to_emp_id=assigned_to_emp_id,
                assigned_by_emp_id=assigned_by_emp_id,
                current_user_id=current_user.user_id,
            )

            if not result:
                raise Exception("Failed to QC reject and reassign")

            logger.info(
                f"Service: Successfully QC rejected and reassigned verification {verification_id}"
            )

            return {
                "verification_id": verification_id,
                "new_status": "QC Reject",
                "assigned_to": {
                    "emp_id": assigned_to_emp_id,
                    "name": result["assigned_to_name"],
                },
                "assignment_date": result["assignment"].assignmentdate.isoformat(),
                "message": f"Verification QC rejected and reassigned to {result['assigned_to_name']}",
            }

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error in QC reject and reassign: {str(e)}")
            raise Exception(f"Failed to QC reject and reassign: {str(e)}")

    def mark_verification_in_progress(self, verification_id, tenant_id, current_user):
        """
        Mark verification as In Progress when the newly assigned user opens it
        """
        try:
            logger.info(
                f"Service: Marking verification {verification_id} as In Progress"
            )

            # Validate inputs
            if not verification_id or not tenant_id:
                raise ValueError("Verification ID and Tenant ID are required")

            # Mark as in progress through DAO
            verification = self.dao.mark_verification_in_progress(
                verification_id=verification_id,
                tenant_id=tenant_id,
                current_user_id=current_user.user_id,
            )

            if not verification:
                raise ValueError("Verification not found")

            logger.info(
                f"Service: Successfully processed status update for verification {verification_id}"
            )

            return {
                "verification_id": verification_id,
                "new_status": verification.verificationstatus,
                "status_updated": verification.verificationstatus == "In Progress",
            }

        except ValueError as e:
            logger.warning(f"Service validation error: {str(e)}")
            raise e
        except Exception as e:
            logger.error(f"Service error marking verification in progress: {str(e)}")
            raise Exception(f"Failed to mark verification in progress: {str(e)}")

    def recreate_verification_record(
        self,
        patient_id,
        original_verification,
        original_field_values,
        practice_id,
        insuranceproviderid,
        practice_fields,
        tenant_id,
        current_user,
    ):
        """
        Recreate verification record using existing EV creation logic
        Updated to use your actual ORM models: EligibilityVerification, EligibilityVerificationInsPlan, etc.
        """
        try:
            logger.info(
                f"EligibilityService: Recreating verification for patient {patient_id}"
            )
            logger.info(
                f"EligibilityService: Original EV {original_verification.verificationid}, "
                f"Carrier: {original_verification.summarycarrier}"
            )

            # Import your actual models
            # from models.eligibility_verification import EligibilityVerification
            from models.eligibility_verification_insplan import (
                EligibilityVerificationInsPlan,
            )
            from models.eligibility_verification_values import (
                EligibilityVerificationValues,
            )

            # Begin database transaction
            try:
                # Step 1: Create new eligibility_verification record using your actual model
                # Get the next verification label number
                max_label = (
                    db.session.query(
                        db.func.max(EligibilityVerification.verificationlabel)
                    )
                    .filter(EligibilityVerification.tenantid == tenant_id)
                    .scalar()
                )

                next_label = (max_label or 0) + 1
                logger.info(
                    f"EligibilityService: Next verification label: {next_label}"
                )

                # Create new EligibilityVerification instance using your actual model fields
                new_verification = EligibilityVerification(
                    tenantid=tenant_id,
                    patient_id=patient_id,
                    practiceid=practice_id,
                    insuranceproviderid=insuranceproviderid,
                    summaryfirstname=original_verification.summaryfirstname,
                    summarylastname=original_verification.summarylastname,
                    summarydob=original_verification.summarydob,
                    summarycarrier=original_verification.summarycarrier,
                    verificationstatus="Open",  # Set as Open for new verification
                    currentstatus="Open",  # Set as Open for new verification
                    verificationlabel=next_label,
                    sourcetype="Recreation",  # Mark as recreated
                    createdby=current_user.user_id,
                    lastmodifiedby=current_user.user_id,
                    createddate=datetime.now(timezone.utc),
                    lastupdateddate=datetime.now(timezone.utc),
                )

                # Add to session and flush to get the ID
                db.session.add(new_verification)
                db.session.flush()

                new_verification_id = new_verification.verificationid
                logger.info(
                    f"EligibilityService: New verification created with ID: {new_verification_id}"
                )

                # Step 2: Create eligibility_verification_insplan record using your actual model
                new_iv_insplan = EligibilityVerificationInsPlan(
                    tenantid=tenant_id,
                    verificationid=new_verification_id,
                    plannum=None,  # NULL for now
                    verificationdate=datetime.now(timezone.utc),
                    verificationstatus="Pending",
                    isactive=True,
                    createdby=current_user.user_id,
                    lastmodifiedby=current_user.user_id,
                    createddate=datetime.now(timezone.utc),
                    lastupdateddate=datetime.now(timezone.utc),
                )

                # Add to session and flush to get the ID
                db.session.add(new_iv_insplan)

                db.session.flush()

                iv_insplan_id = new_iv_insplan.iv_insplan_id
                logger.info(
                    f"EligibilityService: New insplan created with ID: {iv_insplan_id}"
                )

                # Step 3: Create verification values records (empty structure) using your actual model
                new_values = []
                current_time = datetime.now(timezone.utc)

                for field in practice_fields:
                    new_value = EligibilityVerificationValues(
                        tenantid=tenant_id,
                        eligibility_verification_insplanid=iv_insplan_id,
                        practicefieldid=field["practicefieldid"],
                        fieldvalue=None,  # Start with empty values
                        ismanuallyentered=False,
                        source="recreation",
                        datecaptured=current_time,
                        createdby=current_user.user_id,
                        lastmodifiedby=current_user.user_id,
                        createddate=current_time,
                        lastupdateddate=current_time,
                    )
                    new_values.append(new_value)

                # Bulk insert all values
                db.session.add_all(new_values)
                db.session.flush()

                total_values_created = len(new_values)
                logger.info(
                    f"EligibilityService: Created {total_values_created} empty verification value records"
                )

                # Step 4: Populate selective field values from original verification
                populated_count = 0
                if original_field_values:
                    populated_count = self.dao.populate_selective_verification_values(
                        new_verification_id=new_verification_id,
                        iv_insplan_id=iv_insplan_id,
                        original_field_values=original_field_values,
                        tenant_id=tenant_id,
                        updated_by_user_id=current_user.user_id,
                    )
                    logger.info(
                        f"EligibilityService: Populated {populated_count} selective field values"
                    )

                # Step 5: Apply assignment rules to new verification
                assigned_employee_id = None
                try:
                    # Check for auto-assignment rules
                    employee = self.employee_dao.get_employee_by_user_id(
                        current_user.user_id
                    )
                    assigned_employee_id = (
                        self.spreadsheet_processing_dao._get_auto_assignment_orm(
                            practice_id, tenant_id
                        )
                    )
                    if assigned_employee_id:
                        # Update the verification with assignment
                        new_verification.currentowner = assigned_employee_id
                        new_verification.assignedto = assigned_employee_id
                        new_verification.assignedby = employee.emp_id
                        new_verification.assigneddate = datetime.now()
                        logger.info(
                            f"EV record {new_verification.verificationid} auto-assigned to employee {assigned_employee_id}"
                        )
                    else:
                        logger.info(
                            f"No assignment rule found for practice {practice_id} - currentowner remains NULL"
                        )

                except ImportError:
                    logger.warning(
                        f"EligibilityService: AssignmentService not available, skipping auto-assignment"
                    )
                except Exception as assignment_error:
                    logger.warning(
                        f"EligibilityService: Assignment error (non-critical): {str(assignment_error)}"
                    )

                # Commit all changes
                db.session.commit()
                logger.info(f"EligibilityService: Transaction committed successfully")

                # Generate EV number for response
                new_ev_number = f"EV{new_verification.verificationlabel}"

                result = {
                    "new_verification_id": new_verification_id,
                    "new_ev_number": new_ev_number,
                    "iv_insplan_id": iv_insplan_id,
                    "total_fields_created": total_values_created,
                    "selective_fields_populated": populated_count,
                    "original_verification_id": original_verification.verificationid,
                    "patient_id": patient_id,
                    "practice_id": practice_id,
                    "insurance_carrier": original_verification.summarycarrier,
                    "status": "Open",
                    "created_by": current_user.username,
                    "assigned_employee_id": assigned_employee_id,
                }

                logger.info(
                    f"EligibilityService: Successfully recreated verification - "
                    f"Original: {original_verification.verificationid}, New: {new_verification_id}"
                )
                return result

            except Exception as inner_error:
                # Rollback transaction on any error
                db.session.rollback()
                logger.error(
                    f"EligibilityService: Transaction rolled back due to error: {str(inner_error)}"
                )
                raise inner_error

        except Exception as e:
            logger.error(
                f"EligibilityService: Error recreating verification record: {str(e)}"
            )
            import traceback

            logger.error(f"Stack trace: {traceback.format_exc()}")
            raise Exception(f"Failed to recreate verification record: {str(e)}")
