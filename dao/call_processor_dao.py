import logging
import sys
from models import db
from typing import Dict, List, Optional
from models.extracted_data import ExtractedData
from models.patient import Patient
from models.patient_practice import PatientPractice
from models.eligibility_verification import EligibilityVerification
from models.eligibility_verification_insplan import EligibilityVerificationInsPlan
from models.eligibility_verification_values import EligibilityVerificationValues
from models.practice_verification_field import PracticeVerificationField
from models.practice_verification_field_questions import (
    PracticeVerificationFieldQuestion,
)
from models.ada_code_master import AdaCodeMaster
from models.verification_field import VerificationField
from models.fileupload import FileUpload
from models.batch_log import BatchLog
from datetime import datetime, timezone

sys.stdout.reconfigure(encoding="utf-8")
logger = logging.getLogger(__name__)


class CallProcessorDAO:
    def __init__(self, db_session=None):
        """Initialize with optional database session"""
        self.db = db_session or db.session
        logger.info("CallProcessorDAO initialized")

    def get_extracted_data_by_file(self, fileuploadid: int) -> List[Dict]:
        """Get all extracted data records for a specific file - ORM version"""
        try:
            records = (
                self.db.query(ExtractedData)
                .filter_by(fileuploadid=fileuploadid)
                .order_by(ExtractedData.field_name)
                .all()
            )

            result = []
            for record in records:
                result.append(
                    {
                        "extracted_data_id": record.extracted_data_id,
                        "fileuploadid": record.fileuploadid,
                        "field_name": record.field_name,
                        "field_value": record.field_value,
                        "confidence_score": record.confidence_score,
                        "status": record.status,
                        "action_type": record.action_type,
                        "batch_log_id": record.batch_log_id,
                        "created_at": record.created_at,
                        "updated_at": record.updated_at,
                    }
                )

            logger.debug(
                f"Found {len(result)} extracted data records for fileuploadid: {fileuploadid}"
            )
            return result

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error getting extracted data by file: {str(e)}")
            raise

    def check_if_file_already_processed(self, fileuploadid: int) -> bool:
        """Check if extracted data already exists for this file - ORM version"""
        try:
            count = (
                self.db.query(ExtractedData)
                .filter_by(fileuploadid=fileuploadid)
                .count()
            )

            if count > 0:
                logger.warning(
                    f"Extracted data already exists for fileuploadid: {fileuploadid} ({count} records)"
                )
                return True
            else:
                logger.debug(
                    f"No existing extracted data for fileuploadid: {fileuploadid}"
                )
                return False

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error checking for existing extracted data: {str(e)}")
            return False

    def find_patient_by_member_id(self, member_id: str) -> Optional[Dict]:
        """Find patient in database by member ID - ORM version"""
        try:
            patient = self.db.query(Patient).filter_by(idnumber=member_id).first()

            if patient:
                result = {
                    "patient_id": patient.patient_id,
                    "lname": patient.lname,
                    "fname": patient.fname,
                    "birthdate": patient.birthdate,
                    "idnumber": patient.idnumber,
                }
                logger.debug(f"Patient found with memberId: {member_id}")
                return result
            else:
                logger.debug(f"No patient found with memberId: {member_id}")
                return None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error finding patient by member ID: {str(e)}")
            raise

    def get_patient_practice_relationship(self, patientnum: int) -> Optional[Dict]:
        """Get patient-practice relationship - ORM version"""
        try:
            relationship = (
                self.db.query(PatientPractice)
                .filter_by(patient_id=patientnum, isactive=True)
                .first()
            )

            if relationship:
                result = {
                    "patientpracticeid": relationship.patientpracticeid,
                    "practiceid": relationship.practiceid,
                    "practicepatientidentifier": relationship.practicepatientidentifier,
                }
                logger.debug(
                    f"Practice relationship found for patientnum: {patientnum}"
                )
                return result
            else:
                logger.debug(
                    f"No practice relationship found for patientnum: {patientnum}"
                )
                return None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error finding practice relationship: {str(e)}")
            raise

    def get_insurance_plan_id(self, patientnum: int) -> Optional[int]:
        """Get insurance plan ID using 2-step lookup - ORM version"""
        try:
            # Step 1: Get verificationid from eligibility_verification
            verification = (
                self.db.query(EligibilityVerification)
                .filter_by(patient_id=patientnum, tenantid=1)
                .order_by(EligibilityVerification.verificationid.desc())
                .first()
            )

            if not verification:
                logger.debug(
                    f"No eligibility verification record found for patientnum: {patientnum}"
                )
                return None

            verificationid = verification.verificationid
            logger.debug(
                f"Found verificationid: {verificationid} for patientnum: {patientnum}"
            )

            # Step 2: Get iv_insplan_id from eligibility_verification_insplan
            insplan = (
                self.db.query(EligibilityVerificationInsPlan)
                .filter_by(verificationid=verificationid, tenantid=1)
                .order_by(EligibilityVerificationInsPlan.verificationdate.desc())
                .first()
            )

            if insplan:
                iv_insplan_id = insplan.iv_insplan_id
                logger.debug(
                    f"Found iv_insplan_id: {iv_insplan_id} for verificationid: {verificationid}"
                )
                return iv_insplan_id
            else:
                logger.debug(
                    f"No insurance plan found for verificationid: {verificationid}"
                )
                return None

        except Exception as e:
            logger.error(
                f"Error finding insurance plan for patientnum {patientnum}: {str(e)}"
            )
            raise

    def get_practice_verification_fields_for_basic_with_master(
        self, practiceid: int
    ) -> List[Dict]:
        """Get basic verification fields with master field info - Fixed ORM version"""
        try:
            # Using SQLAlchemy join to match the working raw SQL
            fields = (
                self.db.query(
                    PracticeVerificationField.practicefieldid,
                    PracticeVerificationField.practiceid,
                    PracticeVerificationField.fieldid,
                    PracticeVerificationField.adacodeid,
                    VerificationField.fieldname,
                    VerificationField.field_type,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practiceid,
                    PracticeVerificationField.adacodeid.is_(None),
                    VerificationField.field_type == "Basic",
                )
                .order_by(VerificationField.fieldname)
                .all()
            )

            result = []
            for field in fields:
                result.append(
                    {
                        "practicefieldid": field.practicefieldid,
                        "practiceid": field.practiceid,
                        "fieldid": field.fieldid,
                        "adacodeid": field.adacodeid,
                        "fieldname": field.fieldname,  # This will now be 'Patient Name', etc.
                        "field_type": field.field_type,
                    }
                )

            logger.debug(
                f"Retrieved {len(result)} basic verification fields for practice {practiceid}"
            )
            return result

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error getting basic practice verification fields: {str(e)}")
            raise

    def get_practice_verification_fields_for_ada_code(
        self, practiceid: int, ada_code: str
    ) -> List[Dict]:
        """Get practice verification fields for specific ADA code - ORM version"""
        try:
            # Try both formats: exact match and with 'D' prefix
            ada_code_with_d = (
                f"D{ada_code}" if not ada_code.startswith("D") else ada_code
            )

            # Join with ada_code_master
            fields = (
                self.db.query(PracticeVerificationField, AdaCodeMaster)
                .join(
                    AdaCodeMaster,
                    PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practiceid,
                    AdaCodeMaster.code.in_([ada_code, ada_code_with_d]),
                    PracticeVerificationField.isactive == True,
                    AdaCodeMaster.isactive == True,
                )
                .all()
            )

            result = []
            for field, ada_master in fields:
                result.append(
                    {
                        "practicefieldid": field.practicefieldid,
                        "fieldid": field.fieldid,
                        "adacodeid": ada_master.adacodeid,
                        "code": ada_master.code,
                        # Add other fields as needed
                    }
                )

            logger.debug(
                f"Found {len(result)} verification fields for practiceid: {practiceid}, ada_code: {ada_code}"
            )
            return result

        except Exception as e:
            db.session.rollback()
            logger.error(
                f"Error getting practice verification fields for ADA code: {str(e)}"
            )
            raise

    def check_existing_verification_value(
        self, insurance_plan_id: int, practicefieldid: int, adacodeid: int = None
    ) -> str:
        """Check if verification value exists - ORM version"""
        try:
            query = self.db.query(EligibilityVerificationValues).filter_by(
                eligibility_verification_insplanid=insurance_plan_id,
                practicefieldid=practicefieldid,
            )

            if adacodeid is None:
                query = query.filter(
                    (EligibilityVerificationValues.adacodeid.is_(None))
                    | (EligibilityVerificationValues.adacodeid == 0)
                )
            else:
                query = query.filter_by(adacodeid=adacodeid)

            verification_value = query.order_by(
                EligibilityVerificationValues.verificationvalueid.desc()
            ).first()

            if verification_value:
                fieldvalue = verification_value.fieldvalue
                if fieldvalue is None:
                    logger.info(
                        f"Found existing record: fieldvalue = NULL (database null)"
                    )
                    return "NULL"
                else:
                    logger.info(f"Found existing record: fieldvalue = '{fieldvalue}'")
                    return fieldvalue
            else:
                logger.info(f"No existing record found")
                return None

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error checking existing verification value: {str(e)}")
            return None

    def update_verification_value(
        self,
        insurance_plan_id: int,
        practicefieldid: int,
        field_value: str,
        adacodeid: int = None,
        field_type: str = None,
        **kwargs,
    ) -> bool:
        """Update existing verification value - ORM version"""
        try:
            query = self.db.query(EligibilityVerificationValues).filter_by(
                eligibility_verification_insplanid=insurance_plan_id,
                practicefieldid=practicefieldid,
            )

            if adacodeid is None:
                query = query.filter(
                    (EligibilityVerificationValues.adacodeid.is_(None))
                    | (EligibilityVerificationValues.adacodeid == 0)
                )
            else:
                query = query.filter_by(adacodeid=adacodeid)

            verification_value = query.first()

            if verification_value:
                # Update fields
                verification_value.fieldvalue = field_value
                verification_value.source = "call_recording"

                if adacodeid:
                    verification_value.adacodeid = adacodeid

                if field_type:
                    verification_value.field_type = field_type

                # Handle orthodonticsDetails with lifetimeMaximum for additional_data column
                orthodontics_details = kwargs.get("orthodonticsDetails")
                if orthodontics_details is not None:
                    import json

                    lifetime_maximum = orthodontics_details.get("lifetimeMaximum")
                    if lifetime_maximum:
                        additional_data = {"lifetimeMaximum": lifetime_maximum}
                        verification_value.additional_data = json.dumps(additional_data)
                        logger.info(
                            f"Added lifetimeMaximum to additional_data: {lifetime_maximum}"
                        )

                # Update benefit columns
                valid_columns = [
                    "coveragepercent",
                    "percentage",
                    "frequency",
                    "age_limit",
                    "deductible",
                    "history",
                    "history_text",
                ]
                for key, value in kwargs.items():
                    if key in valid_columns and value is not None:
                        setattr(verification_value, key, value)

                self.db.commit()
                logger.info(
                    f"Updated verification value for practicefieldid: {practicefieldid}"
                )
                return True
            else:
                logger.warning(
                    f"No record found to update for practicefieldid: {practicefieldid}"
                )
                return False

        except Exception as e:
            logger.error(f"Error updating verification value: {str(e)}")
            self.db.rollback()
            return False

    def insert_verification_value(
        self,
        insurance_plan_id: int,
        practicefieldid: int,
        field_value: str,
        adacodeid: int = None,
        field_type: str = None,
        **kwargs,
    ) -> bool:
        """Insert new verification value - ORM version"""
        try:
            new_value = EligibilityVerificationValues(
                eligibility_verification_insplanid=insurance_plan_id,
                practicefieldid=practicefieldid,
                fieldvalue=field_value,
                adacodeid=adacodeid,
                field_type=field_type,
                source="call_recording",
            )

            # Handle orthodonticsDetails with lifetimeMaximum for additional_data column
            orthodontics_details = kwargs.get("orthodonticsDetails")
            if orthodontics_details is not None:
                import json

                lifetime_maximum = orthodontics_details.get("lifetimeMaximum")
                if lifetime_maximum:
                    additional_data = {"lifetimeMaximum": lifetime_maximum}
                    new_value.additional_data = json.dumps(additional_data)
                    logger.info(
                        f"Added lifetimeMaximum to additional_data: {lifetime_maximum}"
                    )

            # Add benefit columns
            valid_columns = [
                "coveragepercent",
                "percentage",
                "frequency",
                "age_limit",
                "deductible",
                "history",
                "history_text",
            ]
            for key, value in kwargs.items():
                if key in valid_columns and value is not None:
                    setattr(new_value, key, value)

            self.db.add(new_value)
            self.db.commit()

            logger.debug(
                f"Inserted new verification value for practicefieldid: {practicefieldid}"
            )
            return True

        except Exception as e:
            logger.error(f"Error inserting verification value: {str(e)}")
            self.db.rollback()
            return False

    def insert_extracted_data(self, extracted_data_list: List[Dict]) -> int:
        """Insert multiple extracted data records - ORM version"""
        try:
            records_inserted = 0
            current_time = datetime.now(timezone.utc)

            for data in extracted_data_list:
                # Set default values
                data.setdefault("status", "processed")
                data.setdefault("action_type", "extraction")
                data.setdefault("confidence_score", 90.00)
                data.setdefault("batch_log_id", None)

                record = ExtractedData(
                    fileuploadid=data["fileuploadid"],
                    field_name=data["field_name"],
                    field_value=data["field_value"],
                    confidence_score=data["confidence_score"],
                    status=data["status"],
                    action_type=data["action_type"],
                    batch_log_id=data["batch_log_id"],
                    created_at=current_time,
                    updated_at=current_time,
                )

                self.db.add(record)
                records_inserted += 1

            self.db.commit()
            logger.info(f"Inserted {records_inserted} extracted data records")
            return records_inserted

        except Exception as e:
            logger.error(f"Error inserting extracted data: {str(e)}")
            self.db.rollback()
            raise

    # Add these 3 ORM methods to your ExtractedDataDAO.py file
    # All questions functionality converted from raw SQL to ORM

    def get_practice_verification_field_questions(
        self, practiceid: int, ada_code: str
    ) -> List[Dict]:
        """Get configured questions for a specific practice and ADA code using ORM"""
        try:
            from models.practice_verification_field_questions import (
                PracticeVerificationFieldQuestion,
            )
            from models.practice_verification_field import PracticeVerificationField
            from models.ada_code_master import AdaCodeMaster
            from models import db

            # Query using ORM joins - using YOUR actual field names
            questions = (
                db.session.query(
                    PracticeVerificationFieldQuestion.questionid,
                    PracticeVerificationFieldQuestion.questiontext.label(
                        "question_text"
                    ),
                    PracticeVerificationFieldQuestion.responsetype.label(
                        "question_type"
                    ),  # Using responsetype instead of questiontype
                    PracticeVerificationFieldQuestion.ismandatory.label(
                        "is_required"
                    ),  # Using ismandatory instead of isrequired
                    PracticeVerificationField.practicefieldid,
                    AdaCodeMaster.adacodeid,
                )
                .join(
                    PracticeVerificationField,
                    PracticeVerificationFieldQuestion.practicefieldid
                    == PracticeVerificationField.practicefieldid,
                )
                .join(
                    AdaCodeMaster,
                    PracticeVerificationField.adacodeid == AdaCodeMaster.adacodeid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practiceid,
                    AdaCodeMaster.adacode == ada_code,
                    PracticeVerificationFieldQuestion.isactive == True,
                )
                .all()
            )

            result = []
            for question in questions:
                result.append(
                    {
                        "questionid": question.questionid,
                        "question_text": question.question_text,
                        "question_type": question.question_type,  # This will be responsetype
                        "is_required": question.is_required,  # This will be ismandatory
                        "practicefieldid": question.practicefieldid,
                        "adacodeid": question.adacodeid,
                    }
                )

            logger.info(
                f"Retrieved {len(result)} configured questions for practice {practiceid}, ADA code {ada_code}"
            )
            return result

        except Exception as e:
            logger.error(
                f"Error retrieving practice verification field questions: {str(e)}"
            )
            return []

    def store_question_response(
        self,
        questionid: int,
        verificationvalueid: int,
        response_text: str,
        tenant_id: str,
        additional_info: str = None,
    ) -> bool:
        """Store question response - CHECK FOR DUPLICATES first"""
        try:
            from models.eligibility_verification_questions_response import (
                EligibilityVerificationQuestionResponse,
            )
            from models import db

            # STEP 1: Check if response already exists for this verificationvalueid
            existing_response = (
                db.session.query(EligibilityVerificationQuestionResponse)
                .filter_by(questionid=questionid)
                .first()
            )

            if existing_response:
                # Response already exists - DON'T create duplicate
                logger.info(
                    f"DUPLICATE PREVENTION: Response already exists for verificationvalueid: {verificationvalueid}"
                )
                logger.info(
                    f"Existing response: {existing_response.responsetext[:100]}..."
                )
                logger.info(f"New response: {response_text[:100]}...")
                logger.info("SKIPPING - No duplicate response created")
                return True  # Return True because response exists (not an error)

            # STEP 2: If questionid is None, find existing question for this practicefieldid
            if questionid is None:
                # Get practicefieldid from verificationvalueid
                practicefieldid = self._get_practicefieldid_from_verification_value(
                    verificationvalueid
                )

                if practicefieldid:
                    # Find existing question for this practicefieldid
                    questionid = self._find_existing_question_by_practicefieldid(
                        practicefieldid
                    )

                    if questionid is None:
                        logger.warning(
                            f"No master question found for practicefieldid {practicefieldid} - SKIPPING"
                        )
                        return False
                else:
                    logger.error(
                        f"Could not get practicefieldid for verificationvalueid {verificationvalueid}"
                    )
                    return False

            # STEP 3: Create new response (no duplicate exists)
            logger.info(
                f"Creating NEW response for questionid: {questionid}, verificationvalueid: {verificationvalueid}"
            )

            new_response = EligibilityVerificationQuestionResponse(
                tenant_id=tenant_id,  # Default tenant_id
                questionid=questionid,
                responsetext=response_text,
                isactive=True,
                createddate=datetime.now(timezone.utc),
                lastupdateddate=datetime.now(timezone.utc),
            )

            db.session.add(new_response)
            db.session.commit()

            logger.info(
                f"Successfully stored NEW response for questionid: {questionid}"
            )
            return True

        except Exception as e:
            logger.error(f"Error storing question response: {str(e)}")
            db.session.rollback()
            return False

    def find_general_question_match(
        self, practiceid: int, question_text: str
    ) -> Optional[Dict]:
        """Find matching general question (no ADA code) using smart matching - ORM version"""
        try:
            # Get all general verification fields (adacodeid IS NULL)
            general_fields = (
                self.db.query(
                    PracticeVerificationField,
                    VerificationField,
                    PracticeVerificationFieldQuestion,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .join(
                    PracticeVerificationFieldQuestion,
                    PracticeVerificationField.practicefieldid
                    == PracticeVerificationFieldQuestion.practicefieldid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practiceid,
                    PracticeVerificationField.adacodeid.is_(None),  # General questions
                    PracticeVerificationField.isactive == True,
                    PracticeVerificationFieldQuestion.isactive == True,
                )
                .all()
            )

            if not general_fields:
                logger.warning(
                    f"No general questions found for practiceid: {practiceid}"
                )
                return None

            # Use smart matching to find best question
            best_match = self._find_best_question_match(question_text, general_fields)

            if best_match:
                logger.info(
                    f"Found matching general question: {best_match['questiontext'][:50]}..."
                )
                return best_match
            else:
                logger.warning(
                    f"No matching general question found for: {question_text[:50]}..."
                )
                return None

        except Exception as e:
            logger.error(f"Error finding general question match: {str(e)}")
            return None

    def _find_best_question_match(
        self, transcript_question: str, db_questions: List
    ) -> Optional[Dict]:
        """Find best matching question using keyword + fuzzy matching - WITH DEBUG"""

        logger.info(f"=== DEBUGGING QUESTION MATCHING ===")
        logger.info(f"Transcript question: '{transcript_question}'")
        logger.info(f"Found {len(db_questions)} database questions to match against")

        best_score = 0
        best_match = None

        for i, (pvf, vf, q) in enumerate(db_questions):
            db_question_text = q.questiontext

            logger.info(f"DB Question {i + 1}: '{db_question_text}'")

            # Strategy 1: Keyword matching
            keyword_score = self._calculate_keyword_score(
                transcript_question, db_question_text
            )

            # Strategy 2: Fuzzy matching
            fuzzy_score = self._calculate_fuzzy_score(
                transcript_question, db_question_text
            )

            # Combined score (weighted)
            combined_score = (keyword_score * 0.7) + (fuzzy_score * 0.3)

            logger.info(f"  -> Keyword score: {keyword_score:.3f}")
            logger.info(f"  -> Fuzzy score: {fuzzy_score:.3f}")
            logger.info(f"  -> Combined score: {combined_score:.3f}")

            if combined_score > 0.7 and combined_score > best_score:  # 70% threshold
                best_score = combined_score
                best_match = {
                    "questionid": q.questionid,
                    "practicefieldid": pvf.practicefieldid,
                    "questiontext": db_question_text,
                    "fieldname": vf.fieldname,
                }
                logger.info(f"  -> NEW BEST MATCH! Score: {best_score:.3f}")

        if best_match:
            logger.info(
                f"Final best match (score {best_score:.3f}): {best_match['questiontext']}"
            )
        else:
            logger.warning(
                f"No match found above 0.7 threshold. Best score was: {best_score:.3f}"
            )

        return best_match

    def _calculate_keyword_score(self, transcript_q: str, db_q: str) -> float:
        """Calculate keyword-based similarity score - WITH DEBUG"""
        # Extract and normalize concepts
        transcript_concepts = self._extract_concepts(transcript_q)
        db_concepts = self._extract_concepts(db_q)

        logger.debug(f"    Transcript concepts: {transcript_concepts}")
        logger.debug(f"    DB concepts: {db_concepts}")
        logger.debug(f"    Overlap: {transcript_concepts & db_concepts}")

        if not transcript_concepts:
            return 0.0

        # Calculate overlap
        overlap = len(transcript_concepts & db_concepts)
        score = overlap / len(transcript_concepts)

        return score

    def _calculate_fuzzy_score(self, transcript_q: str, db_q: str) -> float:
        """Calculate fuzzy text similarity score"""
        from difflib import SequenceMatcher

        return SequenceMatcher(None, transcript_q.lower(), db_q.lower()).ratio()

    def _extract_concepts(self, question: str) -> set:
        """Extract key concepts from question text"""
        # Normalize common dental terms
        normalized = question.lower()

        # Term mappings
        term_mappings = {
            "panel": "pano",
            "bite wings": "bwx",
            "bite wing": "bwx",
            "same day": "sameday",
            "coordination of benefits": "cob",
            "missing tooth": "missingtooth",
            "waiting period": "waitingperiod",
            "downgrade": "downgrade",
            "composite": "composite",
            "crown": "crown",
        }

        # Apply mappings
        for old_term, new_term in term_mappings.items():
            normalized = normalized.replace(old_term, new_term)

        # Remove stop words and extract concepts
        stop_words = {
            "can",
            "be",
            "done",
            "on",
            "the",
            "a",
            "an",
            "is",
            "are",
            "if",
            "it",
            "will",
            "do",
            "does",
            "have",
            "has",
            "what",
            "when",
            "where",
            "how",
            "and",
            "or",
            "but",
            "with",
            "for",
            "to",
            "of",
            "in",
            "at",
            "by",
        }

        words = set(normalized.split())
        concepts = {word for word in words if len(word) > 2 and word not in stop_words}

        return concepts

    def _get_practicefieldid_from_verification_value(
        self, verificationvalueid: int
    ) -> Optional[int]:
        """Get practicefieldid from verificationvalueid"""
        try:
            from models.eligibility_verification_values import (
                EligibilityVerificationValues,
            )
            from models import db

            verification_value = (
                db.session.query(EligibilityVerificationValues)
                .filter_by(verificationvalueid=verificationvalueid)
                .first()
            )

            if verification_value:
                return verification_value.practicefieldid
            else:
                logger.warning(
                    f"No verification value found for verificationvalueid: {verificationvalueid}"
                )
                return None

        except Exception as e:
            logger.error(f"Error getting practicefieldid: {str(e)}")
            return None

    def _find_existing_question_by_practicefieldid(
        self, practicefieldid: int
    ) -> Optional[int]:
        """Find existing master question for this practice field"""
        try:
            from models.practice_verification_field_questions import (
                PracticeVerificationFieldQuestion,
            )
            from models import db

            question = (
                db.session.query(PracticeVerificationFieldQuestion)
                .filter_by(practicefieldid=practicefieldid, isactive=True)
                .first()
            )

            if question:
                logger.info(
                    f"Found existing master question ID: {question.questionid} for practicefieldid: {practicefieldid}"
                )
                return question.questionid
            else:
                logger.warning(
                    f"No master question found for practicefieldid: {practicefieldid}"
                )
                return None

        except Exception as e:
            logger.error(f"Error finding existing question: {str(e)}")
            return None

    def get_verification_value_id(
        self, insurance_plan_id: int, practicefieldid: int, adacodeid: int = None
    ) -> Optional[int]:
        """Get verificationvalueid for linking responses using ORM"""
        try:
            from models.eligibility_verification_values import (
                EligibilityVerificationValues,
            )
            from models import db

            # Build query based on whether adacodeid is provided
            query = db.session.query(
                EligibilityVerificationValues.verificationvalueid
            ).filter_by(
                eligibility_verification_insplanid=insurance_plan_id,
                practicefieldid=practicefieldid,
            )

            if adacodeid is None:
                # For basic fields (no ADA code)
                query = query.filter(
                    (EligibilityVerificationValues.adacodeid.is_(None))
                    | (EligibilityVerificationValues.adacodeid == 0)
                )
            else:
                # For ADA-specific fields
                query = query.filter_by(adacodeid=adacodeid)

            # Get the most recent record
            result = query.order_by(
                EligibilityVerificationValues.verificationvalueid.desc()
            ).first()

            if result:
                verificationvalueid = result.verificationvalueid
                logger.info(
                    f"Found verificationvalueid: {verificationvalueid} for practicefieldid: {practicefieldid}, adacodeid: {adacodeid}"
                )
                return verificationvalueid
            else:
                logger.warning(
                    f"No verificationvalueid found for practicefieldid: {practicefieldid}, adacodeid: {adacodeid}"
                )
                return None

        except Exception as e:
            logger.error(f"Error getting verification value ID: {str(e)}")
            return None

    def find_all_questions_for_practicefield(self, practicefieldid: int) -> List[Dict]:
        """Get ALL questions for a practice field (handles multiple questions per field)"""
        try:
            from models.practice_verification_field_questions import (
                PracticeVerificationFieldQuestion,
            )
            from models import db

            questions = (
                db.session.query(PracticeVerificationFieldQuestion)
                .filter_by(practicefieldid=practicefieldid, isactive=True)
                .all()
            )

            result = []
            for q in questions:
                result.append(
                    {
                        "questionid": q.questionid,
                        "questiontext": q.questiontext,
                        "practicefieldid": q.practicefieldid,
                    }
                )

            logger.info(
                f"Found {len(result)} questions for practicefieldid: {practicefieldid}"
            )
            return result

        except Exception as e:
            db.session.rollback()
            logger.error(f"Error finding questions for practicefield: {str(e)}")
            return []

    def find_all_general_questions(self, practiceid: int) -> List[Dict]:
        """Get ALL general questions for smart matching"""
        try:
            from models.practice_verification_field import PracticeVerificationField
            from models.verification_field import VerificationField
            from models.practice_verification_field_questions import (
                PracticeVerificationFieldQuestion,
            )
            from models import db

            general_questions = (
                db.session.query(
                    PracticeVerificationField,
                    VerificationField,
                    PracticeVerificationFieldQuestion,
                )
                .join(
                    VerificationField,
                    PracticeVerificationField.fieldid == VerificationField.fieldid,
                )
                .join(
                    PracticeVerificationFieldQuestion,
                    PracticeVerificationField.practicefieldid
                    == PracticeVerificationFieldQuestion.practicefieldid,
                )
                .filter(
                    PracticeVerificationField.practiceid == practiceid,
                    PracticeVerificationField.adacodeid.is_(None),  # General questions
                    PracticeVerificationField.isactive == True,
                    PracticeVerificationFieldQuestion.isactive == True,
                )
                .all()
            )

            result = []
            for pvf, vf, q in general_questions:
                result.append(
                    {
                        "questionid": q.questionid,
                        "questiontext": q.questiontext,
                        "practicefieldid": pvf.practicefieldid,
                        "fieldname": vf.fieldname,
                    }
                )

            logger.info(
                f"Found {len(result)} general questions for practice: {practiceid}"
            )
            return result

        except Exception as e:
            logger.error(f"Error finding general questions: {str(e)}")
            return []

    def update_existing_response(self, questionid: int, answer_text: str) -> bool:
        """Update ONLY the response text - all other data already exists in database"""
        try:
            from models.eligibility_verification_questions_response import (
                EligibilityVerificationQuestionResponse,
            )
            from models import db

            # Find existing response by questionid
            existing_response = (
                db.session.query(EligibilityVerificationQuestionResponse)
                .filter_by(questionid=questionid, isactive=True)
                .first()
            )

            if existing_response:
                logger.info(f"Updating ONLY responsetext for questionid: {questionid}")

                # UPDATE ONLY the response text - everything else stays as-is
                existing_response.responsetext = answer_text

                existing_response.lastupdateddate = datetime.now(timezone.utc)

                # DO NOT UPDATE any other fields - they already have correct values:
                # - verificationid (already set correctly)
                # - questiontext (already set correctly)
                # - adacodeid (already set correctly)
                # - code (already set correctly)

                db.session.commit()
                logger.info(
                    f"Successfully updated responsetext for questionid: {questionid}"
                )
                return True
            else:
                logger.warning(
                    f"No existing response found for questionid: {questionid}"
                )
                return False

        except Exception as e:
            logger.error(f"Error updating response text: {str(e)}")
            db.session.rollback()
            return False

    def smart_question_matching(
        self, extracted_question_text: str, db_questions: List[Dict]
    ) -> Optional[Dict]:
        """Smart matching algorithm for questions"""
        try:
            best_score = 0
            best_match = None

            logger.debug(
                f"Matching extracted question: '{extracted_question_text[:50]}...'"
            )
            logger.debug(f"Against {len(db_questions)} database questions")

            for db_question in db_questions:
                db_question_text = db_question["questiontext"]

                # Strategy 1: Exact key phrase match (highest priority)
                if self._contains_key_phrases(
                    extracted_question_text, db_question_text
                ):
                    score = 1.0
                    logger.debug(
                        f"  EXACT MATCH found: '{db_question_text[:50]}...' (score: 1.0)"
                    )
                else:
                    # Strategy 2: Keyword matching
                    keyword_score = self._calculate_keyword_similarity(
                        extracted_question_text, db_question_text
                    )

                    # Strategy 3: Fuzzy matching
                    fuzzy_score = self._calculate_fuzzy_similarity(
                        extracted_question_text, db_question_text
                    )

                    # Combined score (70% keyword, 30% fuzzy)
                    score = (keyword_score * 0.7) + (fuzzy_score * 0.3)

                    logger.debug(
                        f"  '{db_question_text[:30]}...': keyword={keyword_score:.2f}, fuzzy={fuzzy_score:.2f}, combined={score:.2f}"
                    )

                if score > 0.6 and score > best_score:  # 60% threshold
                    best_score = score
                    best_match = db_question

            if best_match:
                logger.info(f"[MATCH FOUND] Best match found (score: {best_score:.3f})")
                logger.info(f"   Extracted: '{extracted_question_text[:60]}...'")
                logger.info(f"   Matched:   '{best_match['questiontext'][:60]}...'")
            else:
                logger.warning(
                    f"[NO MATCH] No good match found (best score: {best_score:.3f})"
                )
                logger.warning(f"   Question: '{extracted_question_text[:60]}...'")

            return best_match

        except Exception as e:
            logger.error(f"Error in smart question matching: {str(e)}")
            return None

    def _contains_key_phrases(self, extracted_text: str, db_text: str) -> bool:
        """Check if questions contain similar key phrases for exact matching"""
        extracted_lower = extracted_text.lower()
        db_lower = db_text.lower()

        # Define key phrase patterns for different question types
        key_patterns = [
            # Same day questions
            (["same day", "same time"], ["same day"]),
            # Conjunction/implant questions
            (
                ["conjunction", "implant placement", "implant"],
                ["conjunction", "implant"],
            ),
            # Bone graft questions
            (["bone graft", "7953"], ["bone graft", "conjunction"]),
            (
                ["crown", "prep", "seat date", "payment date"],
                ["crown", "prep", "seat", "payment"],
            ),
            # Panel/Pano questions
            (["panel", "pano"], ["pano", "bwx"]),
            (["bite wing", "bwx"], ["pano", "bwx"]),
            # General policy questions
            (["coordination of benefits", "coordination"], ["coordination"]),
            (["waiting period"], ["waiting period"]),
            (["missing tooth"], ["missing tooth"]),
            (["downgrade"], ["downgrade"]),
            # Code specific questions
            (["4355", "0150"], ["4355", "d0150"]),
            (["pays on prep", "seat date", "prep/seat"], ["prep", "seat", "payment"]),
            # Implant maximum questions
            (
                ["separate implant max", "implant maximum"],
                ["implant", "max", "separate"],
            ),
            # Annual maximum usage questions
            (
                ["annual max", "how much used", "maximum used"],
                ["annual", "max", "used"],
            ),
            # Orthodontic age questions
            (["ortho age", "orthodontic age"], ["ortho", "age", "orthodontic"]),
            # Composite downgrade questions
            (
                ["posterior composites", "downgrade", "molars only"],
                ["posterior", "composite", "downgrade", "molars"],
            ),
            # Prophy and SRP same day questions
            (["prophy", "limited srp", "same day"], ["prophy", "srp", "same day"]),
            # Prophylaxis for medical conditions
            (
                ["prophylaxis", "diabetes", "pregnancy"],
                ["prophylaxis", "diabetes", "pregnancy"],
            ),
            # Prosthetic replacement questions
            (
                ["prosthetic replacement", "replacement rule"],
                ["prosthetic", "replacement", "rule"],
            ),
        ]

        for extracted_keywords, db_keywords in key_patterns:
            # Check if extracted text contains any of the extracted keywords
            extracted_match = any(
                keyword in extracted_lower for keyword in extracted_keywords
            )

            # Check if db text contains any of the db keywords
            db_match = any(keyword in db_lower for keyword in db_keywords)

            # If both match, it's likely the same question type
            if extracted_match and db_match:
                logger.debug(
                    f"    Key phrase match: {extracted_keywords} <-> {db_keywords}"
                )
                return True

        return False

    def _calculate_keyword_similarity(self, text1: str, text2: str) -> float:
        """Calculate keyword-based similarity"""
        words1 = set(text1.lower().split())
        words2 = set(text2.lower().split())

        # Remove stop words - ADD MORE DENTAL-SPECIFIC STOP WORDS
        stop_words = {
            "can",
            "be",
            "done",
            "on",
            "the",
            "a",
            "an",
            "is",
            "are",
            "if",
            "it",
            "and",
            "or",
            "with",
            "for",
            "to",
            "of",
            "in",
            "at",
            "by",
            "yes",
            "no",
            "what",
            "when",
            "where",
            "how",
            "that",
            "this",
            "then",
            "there",
            # ADD THESE DENTAL-SPECIFIC STOP WORDS:
            "any",
            "much",
            "only",
            "rule",
            "question",
            "id",
            "label",  # From your question formats
        }

        words1 = {w for w in words1 if w not in stop_words and len(w) > 2}
        words2 = {w for w in words2 if w not in stop_words and len(w) > 2}

        if not words1 or not words2:
            return 0.0

        intersection = len(words1 & words2)
        union = len(words1 | words2)

        return intersection / union if union > 0 else 0.0

    def _calculate_fuzzy_similarity(self, text1: str, text2: str) -> float:
        """Calculate fuzzy text similarity"""
        from difflib import SequenceMatcher

        return SequenceMatcher(None, text1.lower(), text2.lower()).ratio()

    def insert_file_upload(self, file_data: Dict) -> int:
        """
        Insert a new record into the fileupload table using ORM

        Args:
            file_data: Dictionary containing:
                - uploadfilename: Name of the uploaded file
                - uploadfiletype: Type of the file
                - filerecordtype: Type of record
                - filelocation: Path to the processed file
                - iv_insplan: Insurance plan ID (optional)
                - practiceid: ID of the practice (optional)
                - createdby: ID of the user who created the record (optional)
                - status: Status of the file (optional)

        Returns:
            fileuploadid: ID of the newly created record
        """
        try:
            # Set default values for optional fields if not provided
            file_data.setdefault("iv_insplan", None)
            file_data.setdefault("practiceid", None)
            file_data.setdefault("createdby", None)
            file_data.setdefault("status", "processed")

            # Create new FileUpload record using ORM
            file_upload = FileUpload(
                uploadfilename=file_data["uploadfilename"],
                uploadfiletype=file_data["uploadfiletype"],
                filerecordtype=file_data["filerecordtype"],
                filelocation=file_data["filelocation"],
                iv_insplan=file_data["iv_insplan"],
                practiceid=file_data["practiceid"],
                createdby=file_data["createdby"],
                # status=file_data['status']
            )

            db.session.add(file_upload)
            db.session.flush()  # Get ID without committing
            fileuploadid = file_upload.fileuploadid
            db.session.commit()

            logger.info(f"Inserted file upload record with ID: {fileuploadid}")
            return fileuploadid

        except Exception as e:
            logger.error(f"Error inserting file upload record: {str(e)}")
            db.session.rollback()
            raise

    def get_file_by_id(self, fileuploadid: int) -> Optional[Dict]:
        """
        Get file upload record by ID using ORM

        Args:
            fileuploadid: ID of the file upload record

        Returns:
            Dictionary with file record or None if not found
        """
        try:
            file_upload = (
                db.session.query(FileUpload)
                .filter_by(fileuploadid=fileuploadid)
                .first()
            )

            if file_upload:
                result = {
                    "fileuploadid": file_upload.fileuploadid,
                    "uploadfilename": file_upload.uploadfilename,
                    "uploadfiletype": file_upload.uploadfiletype,
                    "filerecordtype": file_upload.filerecordtype,
                    "filelocation": file_upload.filelocation,
                    "iv_insplan": file_upload.iv_insplan,
                    "createddate": file_upload.createddate,
                    "lastupdateddate": file_upload.lastupdateddate,
                    "practiceid": file_upload.practiceid,
                    "createdby": file_upload.createdby,
                    "lastmodifiedby": file_upload.lastmodifiedby,
                    "status": file_upload.status,
                }
                logger.info(f"Retrieved file upload record with ID: {fileuploadid}")
                return result
            else:
                logger.info(f"File upload record not found with ID: {fileuploadid}")
                return None

        except Exception as e:
            logger.error(f"Error retrieving file upload record: {str(e)}")
            raise

    def get_recent_files(self, limit: int = 10) -> List[Dict]:
        """
        Get recent file upload records using ORM

        Args:
            limit: Maximum number of records to return

        Returns:
            List of dictionaries with file records
        """
        try:
            file_uploads = (
                db.session.query(FileUpload)
                .filter_by(filerecordtype="call_recording")
                .order_by(FileUpload.createddate.desc())
                .limit(limit)
                .all()
            )

            result = []
            for file_upload in file_uploads:
                result.append(
                    {
                        "fileuploadid": file_upload.fileuploadid,
                        "uploadfilename": file_upload.uploadfilename,
                        "uploadfiletype": file_upload.uploadfiletype,
                        "filerecordtype": file_upload.filerecordtype,
                        "filelocation": file_upload.filelocation,
                        "createddate": file_upload.createddate,
                        "lastupdateddate": file_upload.lastupdateddate,
                        "status": file_upload.status,
                    }
                )

            logger.info(f"Retrieved {len(result)} recent file upload records")
            return result

        except Exception as e:
            logger.error(f"Error retrieving recent file upload records: {str(e)}")
            raise

    def update_file_status(self, fileuploadid: int, status: str) -> bool:
        """
        Update file upload status using ORM

        Args:
            fileuploadid: ID of the file upload record
            status: New status value

        Returns:
            True if successful, False otherwise
        """
        try:
            file_upload = (
                db.session.query(FileUpload)
                .filter_by(fileuploadid=fileuploadid)
                .first()
            )

            if file_upload:
                file_upload.status = status
                file_upload.lastupdateddate = datetime.now(timezone.utc)
                db.session.commit()

                logger.info(f"Updated file upload {fileuploadid} status to: {status}")
                return True
            else:
                logger.warning(f"File upload record not found with ID: {fileuploadid}")
                return False

        except Exception as e:
            logger.error(f"Error updating file upload status: {str(e)}")
            db.session.rollback()
            return False

    def update_file_location(self, fileuploadid: int, new_location: str) -> bool:
        """
        Update file location using ORM

        Args:
            fileuploadid: ID of the file upload record
            new_location: New file location

        Returns:
            True if successful, False otherwise
        """
        try:
            file_upload = (
                db.session.query(FileUpload)
                .filter_by(fileuploadid=fileuploadid)
                .first()
            )

            if file_upload:
                file_upload.filelocation = new_location
                file_upload.lastupdateddate = datetime.now(timezone.utc)
                db.session.commit()

                logger.info(
                    f"Updated file upload {fileuploadid} location to: {new_location}"
                )
                return True
            else:
                logger.warning(f"File upload record not found with ID: {fileuploadid}")
                return False

        except Exception as e:
            logger.error(f"Error updating file upload location: {str(e)}")
            db.session.rollback()
            return False

    def check_file_exists_by_name(self, filename: str) -> bool:
        """
        Check if file already exists by filename using ORM

        Args:
            filename: Name of the file to check

        Returns:
            True if file exists, False otherwise
        """
        try:
            count = (
                db.session.query(FileUpload).filter_by(uploadfilename=filename).count()
            )

            if count > 0:
                logger.debug(f"File '{filename}' found in database ({count} records)")
                return True
            else:
                logger.debug(f"File '{filename}' not found in database - new file")
                return False

        except Exception as e:
            logger.error(f"Error checking if file exists: {str(e)}")
            return False

    def get_files_by_type(self, file_type: str, limit: int = 100) -> List[Dict]:
        """
        Get files by record type using ORM

        Args:
            file_type: Type of file records to retrieve
            limit: Maximum number of records to return

        Returns:
            List of dictionaries with file records
        """
        try:
            file_uploads = (
                db.session.query(FileUpload)
                .filter_by(filerecordtype=file_type)
                .order_by(FileUpload.createddate.desc())
                .limit(limit)
                .all()
            )

            result = []
            for file_upload in file_uploads:
                result.append(
                    {
                        "fileuploadid": file_upload.fileuploadid,
                        "uploadfilename": file_upload.uploadfilename,
                        "uploadfiletype": file_upload.uploadfiletype,
                        "filerecordtype": file_upload.filerecordtype,
                        "filelocation": file_upload.filelocation,
                        "createddate": file_upload.createddate,
                        "status": file_upload.status,
                    }
                )

            logger.info(f"Retrieved {len(result)} files of type: {file_type}")
            return result

        except Exception as e:
            logger.error(f"Error retrieving files by type: {str(e)}")
            raise

    def get_file_statistics(self) -> Dict:
        """
        Get file upload statistics using ORM

        Returns:
            Dictionary with statistics
        """
        try:
            # Total files
            total_files = db.session.query(FileUpload).count()

            # Call recording files
            call_recording_files = (
                db.session.query(FileUpload)
                .filter_by(filerecordtype="call_recording")
                .count()
            )

            # Files by status
            processed_files = (
                db.session.query(FileUpload).filter_by(status="processed").count()
            )

            failed_files = (
                db.session.query(FileUpload).filter_by(status="failed").count()
            )

            # Recent files (last 24 hours)
            from datetime import timedelta

            yesterday = datetime.now(timezone.utc) - timedelta(days=1)
            recent_files = (
                db.session.query(FileUpload)
                .filter(FileUpload.createddate >= yesterday)
                .count()
            )

            stats = {
                "total_files": total_files,
                "call_recording_files": call_recording_files,
                "processed_files": processed_files,
                "failed_files": failed_files,
                "recent_files_24h": recent_files,
                "success_rate": (
                    round((processed_files / total_files * 100), 2)
                    if total_files > 0
                    else 0.0
                ),
            }

            logger.info(f"Retrieved file upload statistics: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error getting file upload statistics: {str(e)}")
            return {
                "error": str(e),
                "total_files": 0,
                "call_recording_files": 0,
                "processed_files": 0,
                "failed_files": 0,
                "recent_files_24h": 0,
                "success_rate": 0.0,
            }

    def delete_file_record(self, fileuploadid: int) -> bool:
        """
        Delete file upload record using ORM

        Args:
            fileuploadid: ID of the file upload record to delete

        Returns:
            True if successful, False otherwise
        """
        try:
            file_upload = (
                db.session.query(FileUpload)
                .filter_by(fileuploadid=fileuploadid)
                .first()
            )

            if file_upload:
                db.session.delete(file_upload)
                db.session.commit()

                logger.info(f"Deleted file upload record with ID: {fileuploadid}")
                return True
            else:
                logger.warning(f"File upload record not found with ID: {fileuploadid}")
                return False

        except Exception as e:
            logger.error(f"Error deleting file upload record: {str(e)}")
            db.session.rollback()
            return False

    def get_files_by_date_range(
        self, start_date: datetime, end_date: datetime
    ) -> List[Dict]:
        """
        Get files within a date range using ORM

        Args:
            start_date: Start date for the range
            end_date: End date for the range

        Returns:
            List of dictionaries with file records
        """
        try:
            file_uploads = (
                db.session.query(FileUpload)
                .filter(
                    FileUpload.createddate >= start_date,
                    FileUpload.createddate <= end_date,
                )
                .order_by(FileUpload.createddate.desc())
                .all()
            )

            result = []
            for file_upload in file_uploads:
                result.append(
                    {
                        "fileuploadid": file_upload.fileuploadid,
                        "uploadfilename": file_upload.uploadfilename,
                        "uploadfiletype": file_upload.uploadfiletype,
                        "filerecordtype": file_upload.filerecordtype,
                        "filelocation": file_upload.filelocation,
                        "createddate": file_upload.createddate,
                        "status": file_upload.status,
                    }
                )

            logger.info(
                f"Retrieved {len(result)} files between {start_date} and {end_date}"
            )
            return result

        except Exception as e:
            logger.error(f"Error retrieving files by date range: {str(e)}")
            raise

    def create_batch_log_entry(
        self,
        batch_log_id: int,
        file_name: str,
        status: str,
        error: str = None,
        provider_id: int = None,
        input_type: str = None,
    ) -> int:
        """
        Create a new batch log entry using ORM (matches your actual BatchLog model)

        Args:
            batch_log_id: Batch log identifier
            file_name: Name of the file being processed
            status: Processing status ('PROCESSING', 'SUCCESS', 'ERROR')
            error: Error message if any (optional)
            provider_id: Provider ID (optional)
            input_type: Input type (optional)

        Returns:
            id: Primary key ID of the newly created batch_log record
        """
        try:
            # Create new BatchLog record using ORM - ONLY using fields that exist in your model
            batch_log = BatchLog(
                batch_log_id=batch_log_id,
                file_name=file_name,
                status=status,
                error=error,
                input_type=input_type or "call_recording",  # Default value
                provider_id=provider_id
                or 11,  # Default to Delta Dental provider ID if not provided
                patient_id=None,  # Set to None for call processing
                practice_id=None,  # Set to None for call processing
                # Removed: insurance_verification_id (doesn't exist in your model)
            )

            db.session.add(batch_log)
            db.session.flush()  # Get ID without committing
            record_id = batch_log.id
            db.session.commit()

            logger.info(
                f"Created batch_log entry with ID: {record_id}, batch_log_id: {batch_log_id}"
            )
            return record_id

        except Exception as e:
            logger.error(f"Error creating batch_log entry: {str(e)}")
            db.session.rollback()
            raise

    def insert_batch_log(self, batch_log_data: Dict) -> int:
        """
        Insert a new record into the batch_log table using ORM

        Args:
            batch_log_data: Dictionary containing:
                - batch_log_id: Batch log identifier (integer)
                - file_name: Name of the file being processed
                - status: Processing status ('PROCESSING', 'SUCCESS', 'ERROR')
                - error: Error message if any (optional)
                - patient_id: Patient ID (optional)
                - insurance_verification_id: Insurance verification ID (optional)
                - practice_id: Practice ID (optional)

        Returns:
            id: Primary key ID of the newly created batch_log record
        """
        try:
            # Set default values if not provided
            batch_log_data.setdefault("error", None)
            batch_log_data.setdefault("patient_id", None)
            batch_log_data.setdefault("insurance_verification_id", None)
            batch_log_data.setdefault("practice_id", None)

            # Create new BatchLog record using ORM
            batch_log = BatchLog(
                batch_log_id=batch_log_data["batch_log_id"],
                file_name=batch_log_data["file_name"],
                status=batch_log_data["status"],
                error=batch_log_data["error"],
                patient_id=batch_log_data["patient_id"],
                insurance_verification_id=batch_log_data["insurance_verification_id"],
                practice_id=batch_log_data["practice_id"],
            )

            db.session.add(batch_log)
            db.session.flush()  # Get ID without committing
            batch_log_id = batch_log.id
            db.session.commit()

            logger.info(f"Inserted batch_log record with ID: {batch_log_id}")
            return batch_log_id

        except Exception as e:
            logger.error(f"Error inserting batch_log record: {str(e)}")
            db.session.rollback()
            raise

    def update_batch_log(self, update_data: Dict) -> bool:
        """
        Update batch_log record status using ORM (matches your service call)

        Args:
            update_data: Dictionary containing:
                - id: Primary key ID of the record to update
                - status: New status
                - error: Error message (optional)

        Returns:
            True if successful, False otherwise
        """
        try:
            batch_log_id = update_data.get("id")
            if not batch_log_id:
                logger.error("No ID provided for batch_log update")
                return False

            # Find and update the record using ORM
            batch_log = db.session.query(BatchLog).filter_by(id=batch_log_id).first()

            if batch_log:
                batch_log.status = update_data.get("status", batch_log.status)
                batch_log.error = update_data.get("error", batch_log.error)
                batch_log.updated_at = datetime.now(timezone.utc)

                db.session.commit()
                logger.info(f"Updated batch_log record ID: {batch_log_id}")
                return True
            else:
                logger.warning(f"Batch_log record not found with ID: {batch_log_id}")
                return False

        except Exception as e:
            logger.error(f"Error updating batch_log record: {str(e)}")
            db.session.rollback()
            return False

    def get_batch_log_by_id(self, batch_log_id: int) -> Optional[Dict]:
        """
        Get batch_log record by ID using ORM

        Args:
            batch_log_id: Primary key ID of the batch_log record

        Returns:
            Dictionary with batch_log record or None if not found
        """
        try:
            batch_log = db.session.query(BatchLog).filter_by(id=batch_log_id).first()

            if batch_log:
                result = {
                    "id": batch_log.id,
                    "batch_log_id": batch_log.batch_log_id,
                    "file_name": batch_log.file_name,
                    "status": batch_log.status,
                    "error": batch_log.error,
                    "patient_id": batch_log.patient_id,
                    "insurance_verification_id": batch_log.insurance_verification_id,
                    "practice_id": batch_log.practice_id,
                    "created_at": batch_log.created_at,
                    "updated_at": batch_log.updated_at,
                }
                logger.info(f"Retrieved batch_log record with ID: {batch_log_id}")
                return result
            else:
                logger.info(f"Batch_log record not found with ID: {batch_log_id}")
                return None

        except Exception as e:
            logger.error(f"Error retrieving batch_log record: {str(e)}")
            return None

    def get_recent_batch_logs(self, limit: int = 10) -> List[Dict]:
        """
        Get recent batch_log records using ORM

        Args:
            limit: Maximum number of records to return

        Returns:
            List of dictionaries with batch_log records
        """
        try:
            batch_logs = (
                db.session.query(BatchLog)
                .order_by(BatchLog.created_at.desc())
                .limit(limit)
                .all()
            )

            result = []
            for batch_log in batch_logs:
                result.append(
                    {
                        "id": batch_log.id,
                        "batch_log_id": batch_log.batch_log_id,
                        "file_name": batch_log.file_name,
                        "status": batch_log.status,
                        "error": batch_log.error,
                        "created_at": batch_log.created_at,
                        "updated_at": batch_log.updated_at,
                    }
                )

            logger.info(f"Retrieved {len(result)} recent batch_log records")
            return result

        except Exception as e:
            logger.error(f"Error retrieving recent batch_log records: {str(e)}")
            return []

    def get_batch_log_statistics(self) -> Dict:
        """
        Get batch_log processing statistics using ORM

        Returns:
            Dictionary with statistics
        """
        try:
            # Total records
            total_records = db.session.query(BatchLog).count()

            # Status breakdown
            processing_count = (
                db.session.query(BatchLog).filter_by(status="PROCESSING").count()
            )
            success_count = (
                db.session.query(BatchLog).filter_by(status="SUCCESS").count()
            )
            error_count = db.session.query(BatchLog).filter_by(status="ERROR").count()

            # Recent records (last 24 hours)
            from datetime import timedelta

            yesterday = datetime.now(timezone.utc) - timedelta(days=1)
            recent_count = (
                db.session.query(BatchLog)
                .filter(BatchLog.created_at >= yesterday)
                .count()
            )

            stats = {
                "total_records": total_records,
                "processing_count": processing_count,
                "success_count": success_count,
                "error_count": error_count,
                "recent_count_24h": recent_count,
                "success_rate": (
                    round((success_count / total_records * 100), 2)
                    if total_records > 0
                    else 0.0
                ),
            }

            logger.info(f"Retrieved batch_log statistics: {stats}")
            return stats

        except Exception as e:
            logger.error(f"Error getting batch_log statistics: {str(e)}")
            return {
                "error": str(e),
                "total_records": 0,
                "processing_count": 0,
                "success_count": 0,
                "error_count": 0,
                "recent_count_24h": 0,
                "success_rate": 0.0,
            }
