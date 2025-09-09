from models.practice import Practice, db
from models.insurance_provider import InsuranceProvider
from models.practice_insurance_associations import PracticeInsuranceAssociation
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class PracticeDAO:
    def create_practice(self, data):
        new_practice = Practice(
            tenantid=data.get("tenantid"),
            practicename=data.get("practicename"),
            address=data.get("address"),
            city=data.get("city", ""),
            state=data.get("state", ""),
            zip=data.get("zip", ""),
            contactperson=data.get("contactperson"),
            contactphone=data.get("contactphone"),
            contactemail=data.get("contactemail"),
            pmsintegrationdetails=data.get("pmsintegrationdetails", ""),
            website=data.get("website", ""),
            status="Active",  # always default here
            createddate=datetime.utcnow(),
            lastupdateddate=datetime.utcnow(),
            createdby=data.get("createdby"),
            lastmodifiedby=data.get("createdby"),
        )
        db.session.add(new_practice)
        db.session.commit()
        return new_practice

    def get_all_practices(self):
        return Practice.query.all()

    def get_practice_by_id(self, practice_id):
        return Practice.query.get(practice_id)

    # def update_practice(self, practice_id, updates):
    #     practice = self.get_practice_by_id(practice_id)
    #     if not practice:
    #         return None
    #     for key, value in updates.items():
    #         if key in ['practicename', 'address', 'city', 'state', 'zip', 'contactperson', 'contactphone', 'contactemail', 'pmsintegrationdetails', 'status','website']:
    #             setattr(practice, key, value)
    #     practice.lastupdateddate = datetime.utcnow()
    #     practice.lastmodifiedby = updates.get('lastmodifiedby', practice.lastmodifiedby)
    #     db.session.commit()
    #     return practice
    # Updated Practice DAO (practice_dao.py)
    def update_practice(self, practice_id, updates, updated_by_user_id=None):
        """Update practice with change tracking"""
        logger.info(f"Updating practice with ID: {practice_id}")

        try:
            practice = self.get_practice_by_id(practice_id)
            if not practice:
                logger.info(f"No practice found with ID: {practice_id}")
                return None, None

            # Track changes
            changes_tracked = {}

            # Define updatable fields
            updatable_fields = [
                "practicename",
                "address",
                "city",
                "state",
                "zip",
                "contactperson",
                "contactphone",
                "contactemail",
                "pmsintegrationdetails",
                "status",
                "website",
            ]

            # Track field changes
            for key, value in updates.items():
                if key in updatable_fields:
                    current_value = getattr(practice, key)
                    if current_value != value:
                        changes_tracked[key] = {"old": current_value, "new": value}
                        setattr(practice, key, value)
                        logger.info(
                            f"Practice field '{key}' changed from '{current_value}' to '{value}'"
                        )

            # Only proceed if there are actual changes
            if not changes_tracked:
                logger.info(f"No changes detected for practice {practice_id}")
                return practice, None

            # Update metadata
            practice.lastupdateddate = datetime.utcnow()
            if updated_by_user_id:
                practice.lastmodifiedby = updated_by_user_id

            db.session.commit()

            logger.info(
                f"Successfully updated practice {practice_id} with {len(changes_tracked)} field changes"
            )
            return practice, changes_tracked

        except Exception as e:
            logger.error(f"Error updating practice with ID: {practice_id} - {e}")
            db.session.rollback()
            raise e

    def delete_practice(self, practice_id):
        practice = self.get_practice_by_id(practice_id)
        if not practice:
            return None
        db.session.delete(practice)
        db.session.commit()
        return practice

    # dao/practice_dao.py - ADD this method to existing class
    def get_all_practices_with_associations(self, tenant_id):
        """Get practices with optional insurance associations"""
        practices = Practice.query.filter_by(tenantid=tenant_id).all()

        for practice in practices:
            try:
                # Left join to handle practices without associations
                associations = (
                    db.session.query(InsuranceProvider)
                    .join(
                        PracticeInsuranceAssociation,
                        InsuranceProvider.insuranceproviderid
                        == PracticeInsuranceAssociation.insuranceproviderid,
                    )
                    .filter(
                        PracticeInsuranceAssociation.practice_id == practice.practiceid,
                        PracticeInsuranceAssociation.status == "Active",
                    )
                    .all()
                )

                practice.insurance_associations = associations
            except Exception as e:
                logger.warning(
                    f"Failed to get associations for practice {practice.practiceid}: {e}"
                )
                practice.insurance_associations = []  # Default to empty list

        return practices
