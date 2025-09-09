from models.practice_insurance_associations import PracticeInsuranceAssociation, db
from models.insurance_provider import InsuranceProvider
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class PracticeInsuranceDAO:
    def create_association(self, data):
        """Create a new practice-insurance association or reactivate existing one"""
        try:
            practice_id = data.get("practice_id")
            insurance_id = data.get("insurance_id")

            # Check if there's an existing association (active or inactive)
            existing_association = PracticeInsuranceAssociation.query.filter_by(
                practiceid=practice_id, insuranceproviderid=insurance_id
            ).first()

            if existing_association:
                if existing_association.isactive:
                    # Association already exists and is active
                    logger.info(
                        f"Practice-insurance association already exists and is active: Practice {practice_id} - Insurance {insurance_id}"
                    )
                    return (
                        existing_association,
                        False,
                    )  # False indicates no new record created
                else:
                    # Reactivate existing association
                    existing_association.isactive = True
                    existing_association.networkstatus = "In-Network"
                    existing_association.lastupdateddate = datetime.utcnow()
                    existing_association.lastmodifiedby = data.get("created_by")
                    db.session.commit()
                    logger.info(
                        f"Reactivated practice-insurance association: Practice {practice_id} - Insurance {insurance_id}"
                    )
                    return (
                        existing_association,
                        True,
                    )  # True indicates record was modified
            else:
                # Create new association
                new_association = PracticeInsuranceAssociation(
                    practiceid=practice_id,
                    insuranceproviderid=insurance_id,
                    tenantid=data.get("tenant_id"),
                    networkstatus="In-Network",  # Default to In-Network
                    isactive=True,
                    createddate=datetime.utcnow(),
                    createdby=data.get("created_by"),
                    lastupdateddate=datetime.utcnow(),
                    lastmodifiedby=data.get("created_by"),
                )
                db.session.add(new_association)
                db.session.commit()
                logger.info(
                    f"Created new practice-insurance association: Practice {practice_id} - Insurance {insurance_id}"
                )
                return (
                    new_association,
                    True,
                )  # True indicates record was created/modified

        except Exception as e:
            logger.error(
                f"Error creating/reactivating practice-insurance association: {str(e)}"
            )
            db.session.rollback()
            raise e

    def get_associations_by_practice(self, practice_id):
        """Get all insurance associations for a specific practice"""
        try:
            associations = (
                db.session.query(PracticeInsuranceAssociation, InsuranceProvider)
                .join(
                    InsuranceProvider,
                    PracticeInsuranceAssociation.insuranceproviderid
                    == InsuranceProvider.insuranceproviderid,
                )
                .filter(PracticeInsuranceAssociation.practiceid == practice_id)
                .filter(PracticeInsuranceAssociation.isactive)
                .filter(InsuranceProvider.isactive)
                .all()
            )

            result = []
            for association, insurance in associations:
                result.append(
                    {
                        "association_id": association.associationid,
                        "insurance_id": insurance.insuranceproviderid,
                        "insurance_name": insurance.providername,
                        "insurance_status": "Active"
                        if insurance.isactive
                        else "Inactive",
                        "network_status": association.networkstatus,
                    }
                )
            return result
        except Exception as e:
            logger.error(
                f"Error fetching associations for practice {practice_id}: {str(e)}"
            )
            raise e

    def get_associations_by_tenant(self, tenant_id):
        """Get all practice-insurance associations for a tenant"""
        try:
            return PracticeInsuranceAssociation.query.filter_by(
                tenantid=tenant_id, isactive=True
            ).all()
        except Exception as e:
            logger.error(
                f"Error fetching associations for tenant {tenant_id}: {str(e)}"
            )
            raise e

    def remove_association(self, association_id, modified_by_user_id=None):
        """Remove a practice-insurance association (soft delete with network status change)"""
        try:
            association = PracticeInsuranceAssociation.query.get(association_id)
            if not association:
                logger.warning(f"Association with ID {association_id} not found")
                return None

            # Soft delete with network status change
            association.isactive = False
            association.networkstatus = "Out-Network"
            association.lastupdateddate = datetime.utcnow()
            if modified_by_user_id:
                association.lastmodifiedby = modified_by_user_id

            db.session.commit()
            logger.info(
                f"Removed practice-insurance association with ID: {association_id}, set to Out-Network"
            )
            return association
        except Exception as e:
            logger.error(f"Error removing association {association_id}: {str(e)}")
            db.session.rollback()
            raise e

    def get_association_by_id(self, association_id):
        """Get a specific association by ID"""
        try:
            return PracticeInsuranceAssociation.query.get(association_id)
        except Exception as e:
            logger.error(f"Error fetching association {association_id}: {str(e)}")
            raise e

    def check_association_exists(self, practice_id, insurance_id):
        """Check if an ACTIVE association already exists between practice and insurance"""
        try:
            existing = PracticeInsuranceAssociation.query.filter_by(
                practiceid=practice_id, insuranceproviderid=insurance_id, isactive=True
            ).first()
            return existing is not None
        except Exception as e:
            logger.error(f"Error checking association existence: {str(e)}")
            raise e
