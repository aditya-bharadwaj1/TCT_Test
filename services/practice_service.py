from dao.practice_dao import PracticeDAO
from dao.practice_insurance_dao import PracticeInsuranceDAO
from models.practice import Practice
import logging

logger = logging.getLogger(__name__)


class PracticeService:
    def __init__(self):
        self.dao = PracticeDAO()
        self.practice_insurance_dao = PracticeInsuranceDAO()

    def create(self, data):
        return self.dao.create_practice(data)

    def list_all(self):
        return self.dao.get_all_practices()

    def get(self, practice_id):
        return self.dao.get_practice_by_id(practice_id)

    def update(self, practice_id, updates, updated_by_user_id=None):
        """Update practice with change tracking"""
        return self.dao.update_practice(practice_id, updates, updated_by_user_id)

    def delete(self, practice_id):
        return self.dao.delete_practice(practice_id)

    def list_all_by_tenants(self, tenant_id):
        return Practice.query.filter_by(tenantid=tenant_id).all()

    def list_all_by_tenant(self, tenant_id):
        """Get all practices by tenant with their insurance associations"""
        try:
            practices = Practice.query.filter_by(tenantid=tenant_id).all()

            # Enrich practices with insurance associations
            enriched_practices = []
            for practice in practices:
                # Get insurance associations for this practice
                insurance_associations = (
                    self.practice_insurance_dao.get_associations_by_practice(
                        practice.practiceid
                    )
                )

                # Create practice dict with associations
                practice_dict = {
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
                    "pmsintegrationdetails": practice.pmsintegrationdetails,
                    "website": practice.website,
                    "status": practice.status,
                    "insurance_associations": insurance_associations,  # NEW FIELD
                }
                enriched_practices.append(practice_dict)

            return enriched_practices
        except Exception as e:
            logger.error(
                f"Error fetching practices with associations for tenant {tenant_id}: {str(e)}"
            )
            raise e
