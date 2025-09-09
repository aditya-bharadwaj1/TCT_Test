from models.tenant import Tenant
from models import db

class TenantDAO:
    def get_all(self):
        return Tenant.query.order_by(Tenant.tenant_name).all()

    def get_by_id(self, tenant_id):
        return Tenant.query.get(tenant_id)

    def get_active(self):
        return Tenant.query.filter_by(is_active=True).all()

    def create(self, tenant_data):
        tenant = Tenant(**tenant_data)
        db.session.add(tenant)
        db.session.commit()
        return tenant

    def update(self, tenant_id, update_data):
        tenant = Tenant.query.get(tenant_id)
        if not tenant:
            return None
        for key, value in update_data.items():
            setattr(tenant, key, value)
        db.session.commit()
        return tenant
