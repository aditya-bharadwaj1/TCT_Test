from models import db
from models.template import Template
from models.pdf_output import PdfOutput
from models.pdf_output_history import PdfOutputHistory
from models.eligibility_verification_values import EligibilityVerificationValues
from models.practice_verification_field import PracticeVerificationField
from models.practice_verification_field_questions import (
    PracticeVerificationFieldQuestion,
)  # Added import
from models.eligibility_verification_questions_response import (
    EligibilityVerificationQuestionResponse,
)  # Added import
from models.verification_field import VerificationField
from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
from models.eligibility_verification import EligibilityVerification
from models.practice import Practice
from datetime import datetime, timezone
import logging
import json  # Added import
from sqlalchemy import and_

logger = logging.getLogger(__name__)


class PdfGenerationDAO:
    """DAO for PDF generation operations with history tracking"""

    def __init__(self, db_session=None):
        self.db = db_session or db.session

    def get_template_for_practice(self, tenant_id: int, practice_id: int) -> dict:
        """Get the PDF template for a specific practice"""
        try:
            logger.info(
                f"Fetching template for practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            template = (
                self.db.query(Template)
                .filter_by(
                    tenantid=tenant_id, practiceid=practice_id, issystemdefault=True
                )
                .order_by(Template.lastupdateddate.desc())
                .first()
            )

            if not template:
                logger.warning(
                    f"No template found for practice_id: {practice_id}, tenant_id: {tenant_id}"
                )
                return None

            if not template.pdftemplatefile:
                logger.warning(
                    f"Template found but PDF data is empty for practice_id: {practice_id}"
                )
                return None

            logger.info(
                f"Retrieved template: {template.templatename} (ID: {template.templateid})"
            )

            return {
                "pdf_data": template.pdftemplatefile,
                "template_name": template.templatename,
                "template_id": template.templateid,
            }

        except Exception as e:
            logger.error(f"Error retrieving template: {str(e)}", exc_info=True)
            raise

    def get_verification_field_data(
        self, tenant_id: int, verification_id: int, practice_id: int
    ) -> dict:
        """
        Get verification field data with PDF field label mapping - UPDATED FROM WORKING VERSION
        Returns dict like {'V24.1': {'value': '1/60cm', 'field_type': 'replace'}, 'V24.2': {'value': '100.00', 'field_type': 'replace'}}
        """
        try:
            logger.info(
                f"Fetching field data for verification_id: {verification_id}, practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            # Step 1: Get insurance plan IDs for this verification
            insplan_ids = (
                self.db.query(EligibilityVerificationInsPlan.iv_insplan_id)
                .filter_by(verificationid=verification_id, tenantid=tenant_id)
                .all()
            )

            if not insplan_ids:
                logger.warning(
                    f"No insurance plans found for verification_id: {verification_id}"
                )
                return {}

            insplan_id_list = [plan.iv_insplan_id for plan in insplan_ids]

            # Step 2: Get practice verification fields and their eligibility values using ORM
            field_query = (
                self.db.query(PracticeVerificationField, EligibilityVerificationValues)
                .join(
                    EligibilityVerificationValues,
                    PracticeVerificationField.practicefieldid
                    == EligibilityVerificationValues.practicefieldid,
                )
                .filter(
                    EligibilityVerificationValues.eligibility_verification_insplanid.in_(
                        insplan_id_list
                    ),
                    PracticeVerificationField.practiceid == practice_id,
                    PracticeVerificationField.tenantid == tenant_id,
                    PracticeVerificationField.isactive == True,
                    PracticeVerificationField.pdffieldlabel.isnot(None),
                    PracticeVerificationField.pdffieldlabel != "",
                )
            )

            rows = field_query.all()

            if not rows:
                logger.warning(
                    f"No field data found for verification_id: {verification_id}, practice_id: {practice_id}"
                )
                return {}

            # Step 3: Process the results to extract individual PDF field labels and map them
            field_data = {}

            for practice_field, eligibility_values in rows:
                # Parse the PDF field labels (handle formats like "{V24.1, V24.2, V24.3}")
                pdf_field_labels_raw = practice_field.pdffieldlabel

                # Clean up the field labels - remove braces and split by comma
                pdf_field_labels_clean = pdf_field_labels_raw.replace("{", "").replace(
                    "}", ""
                )
                pdf_labels = [
                    label.strip()
                    for label in pdf_field_labels_clean.split(",")
                    if label.strip()
                ]

                logger.info(
                    f"Processing practice field {practice_field.practicefieldid} with labels: {pdf_labels}"
                )

                # Process each individual PDF field label
                for label in pdf_labels:
                    # Clean up any extra quotes and whitespace
                    label = label.upper().strip().strip("'").strip('"').strip()

                    # Determine the value and field type based on suffix OR use the field value directly
                    mapped_value = None
                    field_type_name = "unknown"

                    if label.endswith(".1"):
                        # .1 = frequency
                        mapped_value = eligibility_values.frequency
                        field_type_name = "frequency"

                    elif label.endswith(".2"):
                        # .2 = coveragepercent
                        mapped_value = (
                            str(eligibility_values.coveragepercent)
                            if eligibility_values.coveragepercent is not None
                            else None
                        )
                        field_type_name = "coveragepercent"

                    elif label.endswith(".3"):
                        # .3 = age_limit
                        mapped_value = eligibility_values.age_limit
                        field_type_name = "age_limit"

                    elif label.endswith(".4"):
                        # .4 = history (date)
                        mapped_value = (
                            str(eligibility_values.history)
                            if eligibility_values.history is not None
                            else None
                        )
                        field_type_name = "history"

                    elif label.endswith(".5"):
                        # .5 = deductable - map met/not met to Yes/No
                        deductable_value = eligibility_values.deductable
                        if deductable_value:
                            deductable_lower = str(deductable_value).lower().strip()
                            if deductable_lower == "met":
                                mapped_value = "Yes"
                            elif deductable_lower == "not met":
                                mapped_value = "No"
                            else:
                                mapped_value = deductable_value
                        else:
                            mapped_value = None
                        field_type_name = "deductable"

                    elif label.endswith(".6"):
                        # .6 = history_text
                        mapped_value = eligibility_values.history_text
                        field_type_name = "history_text"

                    elif label.endswith(".8"):
                        # .8 = additional_data (JSON field) - extract lifetimeMaximum or other data
                        if eligibility_values.additional_data:
                            try:
                                # Parse the JSON string
                                additional_data_dict = json.loads(
                                    eligibility_values.additional_data
                                )
                                # Try to get lifetimeMaximum first, then fall back to the entire dict as string
                                if isinstance(additional_data_dict, dict):
                                    # Check for lifetimeMaximum specifically
                                    if "lifetimeMaximum" in additional_data_dict:
                                        mapped_value = str(
                                            additional_data_dict["lifetimeMaximum"]
                                        )
                                        logger.info(
                                            f"Extracted lifetimeMaximum for .8 suffix: {mapped_value}"
                                        )
                                    else:
                                        # If no lifetimeMaximum, use the first available value or entire dict
                                        if additional_data_dict:
                                            # Get the first value from the dict
                                            first_key = next(iter(additional_data_dict))
                                            mapped_value = str(
                                                additional_data_dict[first_key]
                                            )
                                            logger.info(
                                                f"Using {first_key} value for .8 suffix: {mapped_value}"
                                            )
                                        else:
                                            mapped_value = None
                                            logger.info(
                                                "Empty additional_data dict for .8 suffix"
                                            )
                                else:
                                    # If it's not a dict, use the value as is
                                    mapped_value = str(additional_data_dict)
                                    logger.info(
                                        f"Non-dict additional_data for .8 suffix: {mapped_value}"
                                    )
                            except (json.JSONDecodeError, KeyError, TypeError) as e:
                                logger.warning(
                                    f"Error parsing additional_data for .8 suffix: {e}. "
                                    f"Raw data: {eligibility_values.additional_data}"
                                )
                                # Fall back to using the raw string if parsing fails
                                mapped_value = eligibility_values.additional_data
                        else:
                            mapped_value = None
                            logger.info("No additional_data available for .8 suffix")
                        field_type_name = "additional_data"

                    elif label.endswith(".7"):
                        # .7 = percentage matching with Basic/Preventive/Major values
                        # Get the ADA code from the current verification record
                        if (
                            hasattr(eligibility_values, "adacodeid")
                            and eligibility_values.adacodeid
                        ):
                            ada_code_id = eligibility_values.adacodeid

                            # Get the percentage for this ADA code
                            ada_percentage = eligibility_values.coveragepercent

                            if ada_percentage is not None:
                                logger.info(
                                    f"Processing .7 suffix for ADA code {ada_code_id} with percentage {ada_percentage}%"
                                )

                                # Convert decimal percentage to float for comparison
                                ada_percentage_float = float(ada_percentage)
                                logger.info(
                                    f"ADA percentage as float: {ada_percentage_float}"
                                )

                                # Query to find matching percentages in Basic/Preventive/Major categories
                                matching_categories = []

                                # Get all eligibility values for this verification that have Basic/Preventive/Major descriptions
                                # Note: Basic/Preventive/Major percentages are stored as text in fieldvalue, not coveragepercent
                                category_query = (
                                    self.db.query(
                                        EligibilityVerificationValues,
                                        PracticeVerificationField,
                                    )
                                    .join(
                                        PracticeVerificationField,
                                        EligibilityVerificationValues.practicefieldid
                                        == PracticeVerificationField.practicefieldid,
                                    )
                                    .filter(
                                        EligibilityVerificationValues.eligibility_verification_insplanid.in_(
                                            insplan_id_list
                                        ),
                                        PracticeVerificationField.practiceid
                                        == practice_id,
                                        PracticeVerificationField.tenantid == tenant_id,
                                        PracticeVerificationField.isactive == True,
                                        PracticeVerificationField.practice_field_description.in_(
                                            ["Basic", "Preventive", "Major"]
                                        ),
                                        EligibilityVerificationValues.fieldvalue.isnot(
                                            None
                                        ),
                                        EligibilityVerificationValues.fieldvalue != "",
                                    )
                                )

                                category_results = category_query.all()
                                logger.info(
                                    f"Found {len(category_results)} Basic/Preventive/Major records to check"
                                )

                                for ev_values, pv_field in category_results:
                                    category_name = pv_field.practice_field_description
                                    category_percentage_text = ev_values.fieldvalue

                                    logger.info(
                                        f"Checking {category_name}: '{category_percentage_text}' vs ADA {ada_percentage_float}"
                                    )

                                    # Convert text percentage to float for comparison
                                    try:
                                        # Handle various text formats: "70%", "70", "0.70", etc.
                                        category_percentage_text = str(
                                            category_percentage_text
                                        ).strip()

                                        if category_percentage_text.endswith("%"):
                                            # Remove % and convert
                                            category_percentage_float = float(
                                                category_percentage_text[:-1]
                                            )
                                        else:
                                            category_percentage_float = float(
                                                category_percentage_text
                                            )
                                            # If value is between 0 and 1, assume it's decimal (0.70 = 70%)
                                            if 0 < category_percentage_float < 1:
                                                category_percentage_float *= 100

                                        logger.info(
                                            f"{category_name} percentage as float: {category_percentage_float}"
                                        )

                                        # Compare with tolerance for floating point precision
                                        if (
                                            abs(
                                                ada_percentage_float
                                                - category_percentage_float
                                            )
                                            < 0.01
                                        ):
                                            if category_name not in matching_categories:
                                                matching_categories.append(
                                                    category_name
                                                )
                                                logger.info(
                                                    f"✓ Found matching {category_name} percentage: {category_percentage_float}% matches ADA {ada_percentage_float}%"
                                                )
                                        else:
                                            logger.info(
                                                f"✗ {category_name} percentage {category_percentage_float}% does not match ADA {ada_percentage_float}%"
                                            )

                                    except (ValueError, TypeError) as e:
                                        logger.warning(
                                            f"Could not convert {category_name} percentage '{category_percentage_text}' to float: {e}"
                                        )

                                # Create the result string
                                if matching_categories:
                                    # Sort for consistent output: Basic, Preventive, Major
                                    category_order = {
                                        "Basic": 1,
                                        "Preventive": 2,
                                        "Major": 3,
                                    }
                                    matching_categories.sort(
                                        key=lambda x: category_order.get(x, 4)
                                    )
                                    mapped_value = ", ".join(matching_categories)
                                    logger.info(
                                        f"Mapped .7 suffix to: '{mapped_value}'"
                                    )
                                else:
                                    mapped_value = None
                                    logger.info(
                                        f"No matching categories found for {ada_percentage}% - will not print anything"
                                    )
                            else:
                                mapped_value = None
                                logger.info("No percentage available for .7 suffix")
                        else:
                            mapped_value = None
                            logger.info("No ADA code ID available for .7 suffix")

                        field_type_name = "percentage_categories"

                    else:
                        # For normal fields (V1, V5, PMS1, etc.) - use the fieldvalue directly
                        mapped_value = eligibility_values.fieldvalue
                        field_type_name = "direct_field"

                    # Only add to result if we have a valid value
                    if mapped_value is not None and str(mapped_value).strip():
                        # Transform "Not Applicable" to "No" for all suffix types
                        mapped_value_str = str(mapped_value).strip()
                        if mapped_value_str.lower() == "not applicable":
                            mapped_value_str = "No"
                            logger.info(
                                f"Transformed 'Not Applicable' to 'No' for field '{label}' (suffix type: {field_type_name})"
                            )

                        # Get the replace type from practice field (default to 'replace')
                        replace_type = (
                            practice_field.replace_type.lower()
                            if practice_field.replace_type
                            else "replace"
                        )

                        field_data[label] = {
                            "value": mapped_value_str,
                            "field_type": replace_type,
                        }

                        logger.info(
                            f"Field mapping: '{label}' -> '{mapped_value_str}' (type: {replace_type}, field: {field_type_name})"
                        )
                    else:
                        logger.info(
                            f"Skipping '{label}' - no value available for {field_type_name}"
                        )

            # Step 4: Get question-response data and merge it with field data
            try:
                question_data = self.get_verification_question_data(
                    tenant_id, verification_id, practice_id
                )

                if question_data:
                    logger.info(
                        f"Merging {len(question_data)} question mappings with field data"
                    )
                    # Merge question data into field_data
                    field_data.update(question_data)
                    logger.info(f"Total mappings after merge: {len(field_data)}")
                else:
                    logger.info("No question data to merge")

            except Exception as question_error:
                logger.warning(
                    f"Failed to get question data, continuing with field data only: {question_error}"
                )

            logger.info(
                f"Retrieved {len(field_data)} total mappings (fields + questions) for verification_id: {verification_id}, practice_id: {practice_id}"
            )
            return field_data

        except Exception as e:
            logger.error(f"Error retrieving field data: {str(e)}", exc_info=True)
            raise

    def get_verification_question_data(
        self, tenant_id: int, verification_id: int, practice_id: int
    ) -> dict:
        """
        Get verification question data with PDF field label mapping for question formats like V50_Q1, V47_Q1
        Returns dict like {'V50_Q1': {'value': 'response_text', 'field_type': 'replace'}}
        """
        try:
            logger.info(
                f"Fetching question data for verification_id: {verification_id}, practice_id: {practice_id}, tenant_id: {tenant_id}"
            )

            # Step 1: Query practice questions with their responses
            question_query = (
                self.db.query(
                    PracticeVerificationFieldQuestion,
                    EligibilityVerificationQuestionResponse,
                )
                .join(
                    EligibilityVerificationQuestionResponse,
                    PracticeVerificationFieldQuestion.questionid
                    == EligibilityVerificationQuestionResponse.questionid,
                )
                .filter(
                    EligibilityVerificationQuestionResponse.verificationid
                    == verification_id,
                    PracticeVerificationFieldQuestion.tenant_id == tenant_id,
                    PracticeVerificationFieldQuestion.isactive == True,
                    PracticeVerificationFieldQuestion.pdffieldlabel.isnot(None),
                    PracticeVerificationFieldQuestion.pdffieldlabel != "",
                    EligibilityVerificationQuestionResponse.isactive == True,
                )
            )

            rows = question_query.all()

            if not rows:
                logger.info(
                    f"No question data found for verification_id: {verification_id}, practice_id: {practice_id}"
                )
                return {}

            # Step 2: Process the results to extract PDF field labels and map responses
            question_data = {}

            for question, response in rows:
                # Get the PDF field label(s) - can be single or grouped like "{V22_Q1, V50_Q1}"
                pdf_field_labels_raw = (
                    question.pdffieldlabel.strip() if question.pdffieldlabel else ""
                )

                # Debug logging for question ID 2
                if question.questionid == 2:
                    logger.info(f"Found question ID 2:")
                    logger.info(f"  PDF Field Label(s): '{pdf_field_labels_raw}'")
                    logger.info(f"  Response Text: '{response.responsetext}'")
                    logger.info(f"  Question Text: '{question.questiontext}'")

                if pdf_field_labels_raw and response.responsetext:
                    # Parse the PDF field labels (handle formats like "{V22_Q1, V50_Q1}" or just "V50_Q1")
                    pdf_field_labels_clean = pdf_field_labels_raw.replace(
                        "{", ""
                    ).replace("}", "")
                    pdf_labels = [
                        label.strip().strip("'").strip('"').strip()
                        for label in pdf_field_labels_clean.split(",")
                        if label.strip()
                    ]

                    logger.info(
                        f"Processing question {question.questionid} with labels: {pdf_labels}"
                    )

                    response_text = str(response.responsetext).strip()

                    if response_text:  # Only add if there's a valid response
                        # Transform "Not Applicable" to "No" for consistency with regular fields
                        final_response_text = response_text
                        if response_text.lower() == "not applicable":
                            final_response_text = "No"
                            logger.info(
                                f"Transformed 'Not Applicable' to 'No' for question '{pdf_field_labels_raw}'"
                            )

                        # Process each individual PDF field label
                        for label in pdf_labels:
                            # Clean up the label - use uppercase for consistency
                            label = label.upper().strip()

                            question_data[label] = {
                                "value": final_response_text,
                                "field_type": "replace",  # Questions are typically replaced
                                "question_text": question.questiontext or "",
                                "question_id": question.questionid,
                                "response_id": response.responseid,
                            }

                            logger.info(
                                f"Question mapping: '{label}' -> '{final_response_text}' (Question: {question.questiontext})"
                            )
                    else:
                        logger.info(
                            f"Skipping labels {pdf_labels} - empty response text"
                        )
                else:
                    logger.info(
                        f"Skipping question {question.questionid} - missing PDF label or response"
                    )

            logger.info(
                f"Retrieved {len(question_data)} question mappings for verification_id: {verification_id}"
            )
            return question_data

        except Exception as e:
            logger.error(f"Error retrieving question data: {str(e)}", exc_info=True)
            raise

    def save_pdf_output(
        self,
        tenant_id: int,
        verification_id: int,
        practice_id: int,
        patient_id: int,
        template_id: int,
        pdf_data: bytes,
        filename: str,
        fields_replaced: int,
        generated_by: int,
    ) -> dict:
        """Save PDF with history tracking - handles both new generation and regeneration"""
        try:
            logger.info(
                f"Saving PDF with history for verification_id: {verification_id}"
            )

            current_time = datetime.now(timezone.utc)

            # Check if PDF already exists for this verification
            existing_pdf = (
                self.db.query(PdfOutput)
                .filter_by(verificationid=verification_id, tenantid=tenant_id)
                .first()
            )

            if existing_pdf:
                # REGENERATION: Update existing PDF and manage history
                logger.info(f"Regenerating PDF for verification {verification_id}")

                # 1. Mark old history records as inactive
                self.db.query(PdfOutputHistory).filter_by(
                    pdf_output_id=existing_pdf.pdfid, status="active"
                ).update(
                    {
                        "status": "inactive",
                        "lastmodifiedby": generated_by,
                        "lastupdateddate": current_time,
                    }
                )

                # 2. Update existing PDF in master table
                existing_pdf.pdffile = pdf_data
                existing_pdf.filename = filename
                existing_pdf.fieldsreplaced = fields_replaced
                existing_pdf.generatedby = generated_by
                existing_pdf.generateddate = current_time

                # 3. Create new history record for regenerated PDF
                history_record = PdfOutputHistory(
                    tenantid=tenant_id,
                    practiceid=practice_id,
                    patient_id=patient_id,
                    templateid=template_id,
                    pdffile=pdf_data,
                    filename=filename,
                    action_type="regenerated",
                    action_by=generated_by,
                    status="active",
                    pdf_output_id=existing_pdf.pdfid,
                    createdby=generated_by,
                    lastmodifiedby=generated_by,
                )

                self.db.add(history_record)
                self.db.commit()

                logger.info(f"PDF regenerated with ID: {existing_pdf.pdfid}")
                return {
                    "pdf_id": existing_pdf.pdfid,
                    "history_id": history_record.id,
                    "action": "regenerated",
                    "version": "updated",
                }

            else:
                # NEW GENERATION: Create new PDF and history
                logger.info(f"Generating new PDF for verification {verification_id}")

                # 1. Create new PDF in master table
                new_pdf = PdfOutput(
                    tenantid=tenant_id,
                    verificationid=verification_id,
                    practiceid=practice_id,
                    patient_id=patient_id,
                    templateid=template_id,
                    pdffile=pdf_data,
                    filename=filename,
                    fieldsreplaced=fields_replaced,
                    generatedby=generated_by,
                    status="completed",
                    generateddate=current_time,
                )

                self.db.add(new_pdf)
                self.db.flush()  # Get the pdfid

                # 2. Create history record for new PDF
                history_record = PdfOutputHistory(
                    tenantid=tenant_id,
                    practiceid=practice_id,
                    patient_id=patient_id,
                    templateid=template_id,
                    pdffile=pdf_data,
                    filename=filename,
                    action_type="generated",
                    action_by=generated_by,
                    status="active",
                    pdf_output_id=new_pdf.pdfid,
                    createdby=generated_by,
                    lastmodifiedby=generated_by,
                )

                self.db.add(history_record)
                self.db.commit()

                logger.info(f"New PDF generated with ID: {new_pdf.pdfid}")
                return {
                    "pdf_id": new_pdf.pdfid,
                    "history_id": history_record.id,
                    "action": "generated",
                    "version": "new",
                }

        except Exception as e:
            logger.error(f"Error saving PDF with history: {str(e)}", exc_info=True)
            self.db.rollback()
            raise

    def track_pdf_download(self, pdf_output_id: int, user_id: int) -> bool:
        """Track PDF download by updating history record"""
        try:
            logger.info(f"Tracking download for PDF {pdf_output_id} by user {user_id}")

            # Find active history record for this PDF
            active_history = (
                self.db.query(PdfOutputHistory)
                .filter_by(pdf_output_id=pdf_output_id, status="active")
                .first()
            )

            if active_history:
                # Update action_type to 'downloaded'
                active_history.action_type = "downloaded"
                active_history.lastmodifiedby = user_id
                active_history.lastupdateddate = datetime.now(timezone.utc)

                self.db.commit()

                logger.info(f"Download tracked for PDF {pdf_output_id}")
                return True
            else:
                logger.warning(
                    f"No active history record found for PDF {pdf_output_id}"
                )
                return False

        except Exception as e:
            logger.error(f"Error tracking download: {str(e)}")
            self.db.rollback()
            return False

    def get_generated_pdfs(
        self, tenant_id: int, verification_id: int = None, practice_id: int = None
    ):
        """Get list of generated PDFs with history information"""
        try:
            # Query current PDFs with their active history
            query = (
                self.db.query(
                    PdfOutput.pdfid,
                    PdfOutput.verificationid,
                    PdfOutput.practiceid,
                    PdfOutput.filename,
                    PdfOutput.fieldsreplaced,
                    PdfOutput.status,
                    PdfOutput.generateddate,
                    PdfOutput.generatedby,
                    Practice.practicename,
                    EligibilityVerification.summaryfirstname,
                    EligibilityVerification.summarylastname,
                    PdfOutputHistory.action_type,
                    PdfOutputHistory.createddate.label("history_created"),
                    PdfOutputHistory.id.label("history_id"),
                )
                .join(Practice, PdfOutput.practiceid == Practice.practiceid)
                .join(
                    EligibilityVerification,
                    PdfOutput.verificationid == EligibilityVerification.verificationid,
                )
                .outerjoin(
                    PdfOutputHistory,
                    and_(
                        PdfOutput.pdfid == PdfOutputHistory.pdf_output_id,
                        PdfOutputHistory.status == "active",
                    ),
                )
                .filter(PdfOutput.tenantid == tenant_id)
            )

            if verification_id:
                query = query.filter(PdfOutput.verificationid == verification_id)

            if practice_id:
                query = query.filter(PdfOutput.practiceid == practice_id)

            query = query.order_by(PdfOutput.generateddate.desc())

            results = query.all()

            pdfs = []
            for row in results:
                pdfs.append(
                    {
                        "pdf_id": row.pdfid,
                        "verification_id": row.verificationid,
                        "practice_id": row.practiceid,
                        "practice_name": row.practicename,
                        "patient_name": f"{row.summaryfirstname} {row.summarylastname}",
                        "filename": row.filename,
                        "fields_replaced": row.fieldsreplaced,
                        "status": row.status,
                        "created_date": row.generateddate.isoformat()
                        if row.generateddate
                        else None,
                        "generated_by": row.generatedby,
                        "current_action": row.action_type,  # Current action from history
                        "history_id": row.history_id,
                    }
                )

            return pdfs

        except Exception as e:
            logger.error(f"Error getting PDFs with history: {str(e)}")
            raise

    def get_pdf_history(self, pdf_output_id: int, tenant_id: int):
        """Get complete history for a specific PDF"""
        try:
            history_records = (
                self.db.query(PdfOutputHistory)
                .filter_by(pdf_output_id=pdf_output_id, tenantid=tenant_id)
                .order_by(PdfOutputHistory.createddate.desc())
                .all()
            )

            history = []
            for record in history_records:
                history.append(
                    {
                        "history_id": record.id,
                        "action_type": record.action_type,
                        "action_by": record.action_by,
                        "status": record.status,
                        "created_date": record.createddate.isoformat()
                        if record.createddate
                        else None,
                        "filename": record.filename,
                    }
                )

            return history

        except Exception as e:
            logger.error(f"Error getting PDF history: {str(e)}")
            raise

    def get_pdf_content(self, tenant_id: int, pdf_id: int):
        """Get PDF content by ID"""
        try:
            pdf_record = (
                self.db.query(PdfOutput)
                .filter_by(pdfid=pdf_id, tenantid=tenant_id)
                .first()
            )

            if not pdf_record:
                return None

            return {
                "pdf_data": pdf_record.pdffile,
                "filename": pdf_record.filename,
                "verification_id": pdf_record.verificationid,
                "practice_id": pdf_record.practiceid,
            }

        except Exception as e:
            logger.error(f"Error getting PDF content: {str(e)}")
            raise
