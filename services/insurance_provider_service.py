from dao.insurance_provider_dao import InsuranceProviderDAO

class InsuranceProviderService:
    def __init__(self):
        self.dao = InsuranceProviderDAO()

    def create(self, data):
        return self.dao.create_provider(data)

    def list_all(self):
        return self.dao.get_all_providers()

    def get(self, provider_id):
        return self.dao.get_provider_by_id(provider_id)

    # def update_provider(self, provider_id, updates):
    #     return self.dao.update_provider(provider_id, updates)
    def update_provider(self, provider_id, updates, updated_by_user_id=None):
        """Update insurance provider with change tracking"""
        return self.dao.update_provider(provider_id, updates, updated_by_user_id)
    def delete(self, provider_id):
        return self.dao.delete_provider(provider_id)