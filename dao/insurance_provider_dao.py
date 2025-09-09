from models.insurance_provider import InsuranceProvider
from models import db
from datetime import datetime
import logging

logger = logging.getLogger(__name__)

class InsuranceProviderDAO:
    def create_provider(self, data):
        provider = InsuranceProvider(
            providername=data['ProviderName'],
            phonenumber=data.get('PhoneNumber'),
            email=data.get('Email'),
            website=data.get('Website'),
            address=data.get('Address'),
            city=data.get('City'),
            state=data.get('State'),
            zip=data.get('Zip'),
            isactive=True,
            createdby=data['CreatedBy'],
            createddate=datetime.utcnow(),
            lastupdateddate=datetime.utcnow()
        )
        db.session.add(provider)
        db.session.commit()
        return provider

    def get_all_providers(self):
        return InsuranceProvider.query.all()

    def get_provider_by_id(self, provider_id):
        return InsuranceProvider.query.get(provider_id)

    # def update_provider(self, provider_id, data):
    #     provider = InsuranceProvider.query.get(provider_id)
    #     if not provider:
    #         return None
    #
    #     provider.providername = data.get('ProviderName', provider.providername)
    #     provider.email = data.get('Email', provider.email)
    #     provider.website = data.get('Website', provider.website)
    #     provider.address = data.get('Address', provider.address)
    #     provider.phonenumber = data.get('PhoneNumber', provider.phonenumber)
    #     provider.city = data.get('City', provider.city)
    #     provider.state = data.get('State', provider.state)
    #     provider.zip = data.get('Zip', provider.zip)
    #     provider.isactive = data.get('IsActive', provider.isactive)
    #     provider.lastupdateddate = datetime.utcnow()
    #     db.session.commit()
    #     return provider

    # Updated Insurance Provider DAO (insurance_provider_dao.py)
    def update_provider(self, provider_id, data, updated_by_user_id=None):
        """Update insurance provider with change tracking"""
        logger.info(f"Updating insurance provider with ID: {provider_id}")

        try:
            provider = InsuranceProvider.query.get(provider_id)
            if not provider:
                logger.info(f"No insurance provider found with ID: {provider_id}")
                return None, None

            # Track changes
            changes_tracked = {}

            # Define updatable fields mapping (frontend -> database)
            field_mapping = {
                'ProviderName': 'providername',
                'PhoneNumber': 'phonenumber',
                'Email': 'email',
                'Website': 'website',
                'Address': 'address',
                'City': 'city',
                'State': 'state',
                'Zip': 'zip',
                'IsActive': 'isactive'
            }

            # Track field changes
            for frontend_key, db_field in field_mapping.items():
                if frontend_key in data:
                    new_value = data[frontend_key]
                    current_value = getattr(provider, db_field)

                    if current_value != new_value:
                        changes_tracked[frontend_key] = {
                            'old': current_value,
                            'new': new_value
                        }
                        setattr(provider, db_field, new_value)
                        logger.info(f"Provider field '{frontend_key}' changed from '{current_value}' to '{new_value}'")

            # Only proceed if there are actual changes
            if not changes_tracked:
                logger.info(f"No changes detected for insurance provider {provider_id}")
                return provider, None

            # Update metadata
            provider.lastupdateddate = datetime.utcnow()
            if updated_by_user_id:
                provider.lastmodifiedby = updated_by_user_id

            db.session.commit()

            logger.info(
                f"Successfully updated insurance provider {provider_id} with {len(changes_tracked)} field changes")
            return provider, changes_tracked

        except Exception as e:
            logger.error(f"Error updating insurance provider with ID: {provider_id} - {e}")
            db.session.rollback()
            raise e

    def delete_provider(self, provider_id):
        provider = self.get_provider_by_id(provider_id)
        if not provider:
            return None
        db.session.delete(provider)
        db.session.commit()
        return provider