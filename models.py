from flask_sqlalchemy import SQLAlchemy
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime

db = SQLAlchemy()

class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(20), nullable=True)
    password_hash = db.Column(db.String(255), nullable=False)
    latitude = db.Column(db.Float, nullable=True)
    longitude = db.Column(db.Float, nullable=True)
    city = db.Column(db.String(120), nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    # settings
    push_notifications = db.Column(db.Boolean, default=True)
    sms_alerts = db.Column(db.Boolean, default=True)
    sound_alerts = db.Column(db.Boolean, default=True)
    share_location = db.Column(db.Boolean, default=True)
    alert_radius_km = db.Column(db.Integer, default=10)
    language = db.Column(db.String(10), default='en')

    def set_password(self, pwd):
        self.password_hash = generate_password_hash(pwd)

    def check_password(self, pwd):
        return check_password_hash(self.password_hash, pwd)

    def to_dict(self):
        return {
            'id': self.id, 'name': self.name, 'email': self.email,
            'phone': self.phone, 'city': self.city,
            'latitude': self.latitude, 'longitude': self.longitude,
            'push_notifications': self.push_notifications,
            'sms_alerts': self.sms_alerts,
            'sound_alerts': self.sound_alerts,
            'share_location': self.share_location,
            'alert_radius_km': self.alert_radius_km,
            'language': self.language,
        }


class Alert(db.Model):
    __tablename__ = 'alerts'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=False)
    alert_type = db.Column(db.String(50), nullable=False)  # critical, warning, advisory, info
    icon = db.Column(db.String(10), default='⚠️')
    location = db.Column(db.String(200))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    radius_km = db.Column(db.Float, default=5.0)
    source = db.Column(db.String(100), default='System')
    active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'title': self.title, 'description': self.description,
            'type': self.alert_type, 'icon': self.icon, 'location': self.location,
            'latitude': self.latitude, 'longitude': self.longitude,
            'radius_km': self.radius_km, 'source': self.source,
            'active': self.active,
            'created_at': self.created_at.isoformat(),
            'time_ago': time_ago(self.created_at),
        }


class Shelter(db.Model):
    __tablename__ = 'shelters'
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(200), nullable=False)
    shelter_type = db.Column(db.String(100))
    description = db.Column(db.Text)
    address = db.Column(db.String(300))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    capacity = db.Column(db.Integer, default=100)
    occupied = db.Column(db.Integer, default=0)
    status = db.Column(db.String(20), default='open')  # open, full, closed
    icon = db.Column(db.String(10), default='🏕️')
    phone = db.Column(db.String(20))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'name': self.name, 'type': self.shelter_type,
            'description': self.description, 'address': self.address,
            'latitude': self.latitude, 'longitude': self.longitude,
            'capacity': self.capacity, 'occupied': self.occupied,
            'status': self.status, 'icon': self.icon, 'phone': self.phone,
        }


class CommunityPost(db.Model):
    __tablename__ = 'community_posts'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    author_name = db.Column(db.String(120))
    content = db.Column(db.Text, nullable=False)
    tag = db.Column(db.String(30), default='info')  # help, info, resource
    location = db.Column(db.String(200))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    likes = db.Column(db.Integer, default=0)
    acknowledgements = db.Column(db.Integer, default=0)
    official = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='posts')

    def to_dict(self):
        return {
            'id': self.id,
            'user_id': self.user_id,
            'author_name': self.author_name or (self.user.name if self.user else 'Anonymous'),
            'content': self.content,
            'tag': self.tag,
            'location': self.location,
            'likes': self.likes,
            'acknowledgements': self.acknowledgements,
            'official': self.official,
            'created_at': self.created_at.isoformat(),
            'time_ago': time_ago(self.created_at),
        }


class IncidentReport(db.Model):
    __tablename__ = 'incident_reports'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    incident_type = db.Column(db.String(100), nullable=False)
    severity = db.Column(db.String(20), nullable=False)
    location = db.Column(db.String(300), nullable=False)
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    description = db.Column(db.Text, nullable=False)
    contact = db.Column(db.String(50))
    status = db.Column(db.String(20), default='pending')  # pending, acknowledged, resolved
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'incident_type': self.incident_type,
            'severity': self.severity, 'location': self.location,
            'latitude': self.latitude, 'longitude': self.longitude,
            'description': self.description, 'contact': self.contact,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
            'time_ago': time_ago(self.created_at),
        }


class EmergencyLog(db.Model):
    __tablename__ = 'emergency_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'))
    user_name = db.Column(db.String(120))
    latitude = db.Column(db.Float)
    longitude = db.Column(db.Float)
    city = db.Column(db.String(120))
    message = db.Column(db.Text)
    status = db.Column(db.String(20), default='dispatched')
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'user_name': self.user_name,
            'latitude': self.latitude, 'longitude': self.longitude,
            'city': self.city, 'message': self.message,
            'status': self.status,
            'created_at': self.created_at.isoformat(),
        }


class Resource(db.Model):
    __tablename__ = 'resources'
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text)
    category = db.Column(db.String(50))  # first-aid, kit, guide
    icon = db.Column(db.String(10), default='📘')
    color = db.Column(db.String(20), default='blue')
    content = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def to_dict(self):
        return {
            'id': self.id, 'title': self.title,
            'description': self.description,
            'category': self.category,
            'icon': self.icon, 'color': self.color,
            'content': self.content,
        }


def time_ago(dt):
    """Convert datetime to human readable time ago."""
    if not dt: return ''
    now = datetime.utcnow()
    diff = now - dt
    seconds = diff.total_seconds()
    if seconds < 60: return 'just now'
    if seconds < 3600: return f'{int(seconds//60)} min ago'
    if seconds < 86400: return f'{int(seconds//3600)} hr ago'
    if seconds < 604800: return f'{int(seconds//86400)} days ago'
    return dt.strftime('%d %b %Y')