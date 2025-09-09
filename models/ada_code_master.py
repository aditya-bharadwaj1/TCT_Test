from datetime import datetime, timezone
from models import db  # Ensure `db` is your SQLAlchemy instance


class AdaCodeMaster(db.Model):
    __tablename__ = 'ada_code_master'

    adacodeid = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(5), nullable=False)
    description = db.Column(db.String(255), nullable=False)

    isactive = db.Column(db.Boolean, default=True)
    createddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc))
    lastupdateddate = db.Column(db.DateTime(timezone=True), default=datetime.now(timezone.utc), onupdate=datetime.now(timezone.utc))

    createdby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # Assumes foreign key; adjust if needed
    lastmodifiedby = db.Column(db.Integer, db.ForeignKey('users.user_id'))  # Assumes foreign key; adjust if needed
