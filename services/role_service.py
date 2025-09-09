from dao.role_dao import RoleDAO

class RoleService:
    def __init__(self):
        self.dao = RoleDAO()

    def get_by_name(self, name):
        return self.dao.get_by_name(name)

    def get_all_roles(self):
        return self.dao.get_all()

    def create_role(self, role_data):
        return self.dao.create(role_data)