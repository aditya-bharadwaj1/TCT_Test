from dao.practice_insurance_dao import PracticeInsuranceDAO
import logging

logger = logging.getLogger(__name__)


class PracticeInsuranceService:
    def __init__(self):
        self.dao = PracticeInsuranceDAO()

    def create_association(self, data):
        """Create a new practice-insurance association or reactivate existing one"""
        return self.dao.create_association(data)

    def get_associations_by_practice(self, practice_id):
        """Get all insurance associations for a specific practice"""
        return self.dao.get_associations_by_practice(practice_id)

    def get_associations_by_tenant(self, tenant_id):
        """Get all practice-insurance associations for a tenant"""
        return self.dao.get_associations_by_tenant(tenant_id)

    def remove_association(self, association_id, modified_by_user_id=None):
        """Remove a practice-insurance association"""
        return self.dao.remove_association(association_id, modified_by_user_id)

    def get_association_by_id(self, association_id):
        """Get a specific association by ID"""
        return self.dao.get_association_by_id(association_id)

    def check_association_exists(self, practice_id, insurance_id):
        """Check if an association already exists between practice and insurance"""
        return self.dao.check_association_exists(practice_id, insurance_id)
