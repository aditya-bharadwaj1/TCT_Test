from models.role import Role
from models import db

class RoleDAO:
    def get_by_name(self, name):
        return Role.query.filter_by(role_name=name).first()

    def get_all(self):
        return Role.query.all()

    def create(self, role_data):
        role = Role(**role_data)
        db.session.add(role)
        db.session.commit()
        return role
