from dao.tenant_dao import TenantDAO

class TenantService:
    def __init__(self):
        self.dao = TenantDAO()

    def list_active(self):
        return self.dao.get_active()

    def get_by_id(self, tenant_id):
        return self.dao.get_by_id(tenant_id)

    def create(self, tenant_data):
        return self.dao.create(tenant_data)

    def update(self, tenant_id, update_data):
        return self.dao.update(tenant_id, update_data)
