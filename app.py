from flask import Flask, render_template, request, jsonify, session, redirect, url_for
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from flask_cors import CORS
from flask_socketio import SocketIO, emit
from datetime import datetime
import math, re, os

from config import Config
from models import db, User, Alert, Shelter, CommunityPost, IncidentReport, EmergencyLog, Resource

socketio = SocketIO(cors_allowed_origins="*", async_mode='threading')
login_manager = LoginManager()
login_manager.login_view = 'index'

def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    db.init_app(app)
    login_manager.init_app(app)
    CORS(app, supports_credentials=True)
    socketio.init_app(app)

    @login_manager.user_loader
    def load_user(user_id):
        return User.query.get(int(user_id))

    # ─── Helpers ───
    def haversine(lat1, lon1, lat2, lon2):
        """Great-circle distance in km."""
        if None in (lat1, lon1, lat2, lon2): return 9999.0
        R = 6371.0
        dlat = math.radians(lat2 - lat1)
        dlon = math.radians(lon2 - lon1)
        a = (math.sin(dlat/2)**2 +
             math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon/2)**2)
        return 2 * R * math.asin(math.sqrt(a))

    def valid_email_or_phone(s):
        return bool(re.match(r'^[\w\.-]+@[\w\.-]+\.\w+$|^\+?\d{10,15}$', s))

    # ════════════════════════════════════════
    # PAGE ROUTES
    # ════════════════════════════════════════
    @app.route('/')
    def index():
        if current_user.is_authenticated:
            return redirect(url_for('dashboard'))
        return render_template('index.html')

    @app.route('/dashboard')
    @login_required
    def dashboard():
        return render_template('dashboard.html', user=current_user)

    # ════════════════════════════════════════
    # AUTH API
    # ════════════════════════════════════════
    @app.route('/api/signup', methods=['POST'])
    def api_signup():
        data = request.get_json() or {}
        name = (data.get('name') or '').strip()
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''
        confirm = data.get('confirm_password') or ''

        if not name or len(name) < 2:
            return jsonify({'ok': False, 'error': 'Please enter a valid name'}), 400
        if not email or not valid_email_or_phone(email):
            return jsonify({'ok': False, 'error': 'Invalid email or phone'}), 400
        if len(password) < 6:
            return jsonify({'ok': False, 'error': 'Password must be at least 6 characters'}), 400
        if password != confirm:
            return jsonify({'ok': False, 'error': 'Passwords do not match'}), 400
        if User.query.filter_by(email=email).first():
            return jsonify({'ok': False, 'error': 'Email already registered'}), 400

        user = User(name=name, email=email,
                    phone=email if email.isdigit() else None)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        login_user(user, remember=True)
        return jsonify({'ok': True, 'user': user.to_dict()})

    @app.route('/api/login', methods=['POST'])
    def api_login():
        data = request.get_json() or {}
        email = (data.get('email') or '').strip().lower()
        password = data.get('password') or ''

        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(password):
            return jsonify({'ok': False, 'error': 'Invalid credentials'}), 401

        login_user(user, remember=True)
        return jsonify({'ok': True, 'user': user.to_dict()})

    @app.route('/api/logout', methods=['POST'])
    @login_required
    def api_logout():
        logout_user()
        return jsonify({'ok': True})

    @app.route('/api/me')
    @login_required
    def api_me():
        return jsonify({'ok': True, 'user': current_user.to_dict()})

    # ════════════════════════════════════════
    # LOCATION
    # ════════════════════════════════════════
    @app.route('/api/update-location', methods=['POST'])
    @login_required
    def api_update_location():
        data = request.get_json() or {}
        current_user.latitude = data.get('latitude')
        current_user.longitude = data.get('longitude')
        current_user.city = data.get('city')
        db.session.commit()
        return jsonify({'ok': True})

    # ════════════════════════════════════════
    # ALERTS
    # ════════════════════════════════════════
    @app.route('/api/alerts')
    @login_required
    def api_alerts():
        alert_type = request.args.get('type', 'all')
        q = Alert.query.filter_by(active=True)
        if alert_type != 'all':
            q = q.filter_by(alert_type=alert_type)
        alerts = q.order_by(Alert.created_at.desc()).all()
        return jsonify({'ok': True, 'alerts': [a.to_dict() for a in alerts]})

    @app.route('/api/alerts/nearby')
    @login_required
    def api_alerts_nearby():
        """Get alerts within user's radius."""
        if not current_user.latitude:
            alerts = Alert.query.filter_by(active=True).order_by(Alert.created_at.desc()).limit(5).all()
            return jsonify({'ok': True, 'alerts': [a.to_dict() for a in alerts]})

        nearby = []
        for a in Alert.query.filter_by(active=True).all():
            if a.latitude and a.longitude:
                dist = haversine(current_user.latitude, current_user.longitude,
                                 a.latitude, a.longitude)
                if dist <= (current_user.alert_radius_km or 10) + (a.radius_km or 5):
                    d = a.to_dict()
                    d['distance_km'] = round(dist, 1)
                    nearby.append(d)
            else:
                nearby.append(a.to_dict())
        nearby.sort(key=lambda x: x.get('distance_km', 999))
        return jsonify({'ok': True, 'alerts': nearby})

    @app.route('/api/alerts', methods=['POST'])
    @login_required
    def api_create_alert():
        """Admin can create alerts. For demo, any user can."""
        data = request.get_json() or {}
        alert = Alert(
            title=data.get('title'),
            description=data.get('description'),
            alert_type=data.get('type', 'advisory'),
            icon=data.get('icon', '⚠️'),
            location=data.get('location'),
            latitude=data.get('latitude'),
            longitude=data.get('longitude'),
            radius_km=data.get('radius_km', 5),
            source=data.get('source', current_user.name),
        )
        db.session.add(alert)
        db.session.commit()
        # Broadcast via Socket.IO
        socketio.emit('new_alert', alert.to_dict(), namespace='/')
        return jsonify({'ok': True, 'alert': alert.to_dict()})

    # ════════════════════════════════════════
    # SHELTERS
    # ════════════════════════════════════════
    @app.route('/api/shelters')
    @login_required
    def api_shelters():
        shelters = Shelter.query.all()
        result = []
        for s in shelters:
            d = s.to_dict()
            if current_user.latitude and s.latitude:
                d['distance_km'] = round(haversine(
                    current_user.latitude, current_user.longitude,
                    s.latitude, s.longitude), 1)
            else:
                d['distance_km'] = None
            result.append(d)
        result.sort(key=lambda x: x.get('distance_km') or 999)
        return jsonify({'ok': True, 'shelters': result})

    @app.route('/api/shelters/nearby')
    @login_required
    def api_shelters_nearby():
        shelters = Shelter.query.filter_by(status='open').all()
        result = []
        for s in shelters:
            d = s.to_dict()
            if current_user.latitude and s.latitude:
                d['distance_km'] = round(haversine(
                    current_user.latitude, current_user.longitude,
                    s.latitude, s.longitude), 1)
            else:
                d['distance_km'] = 0
            result.append(d)
        result.sort(key=lambda x: x['distance_km'])
        return jsonify({'ok': True, 'shelters': result[:3]})

    # ════════════════════════════════════════
    # COMMUNITY
    # ════════════════════════════════════════
    @app.route('/api/community/posts')
    @login_required
    def api_posts():
        posts = CommunityPost.query.order_by(CommunityPost.created_at.desc()).limit(50).all()
        return jsonify({'ok': True, 'posts': [p.to_dict() for p in posts]})

    @app.route('/api/community/posts', methods=['POST'])
    @login_required
    def api_create_post():
        data = request.get_json() or {}
        content = (data.get('content') or '').strip()
        if not content:
            return jsonify({'ok': False, 'error': 'Content cannot be empty'}), 400
        post = CommunityPost(
            user_id=current_user.id,
            author_name=current_user.name,
            content=content,
            tag=data.get('tag', 'info'),
            location=data.get('location') or current_user.city,
            latitude=current_user.latitude,
            longitude=current_user.longitude,
        )
        db.session.add(post)
        db.session.commit()
        # Broadcast
        socketio.emit('new_post', post.to_dict(), namespace='/')
        return jsonify({'ok': True, 'post': post.to_dict()})

    @app.route('/api/community/posts/<int:post_id>/like', methods=['POST'])
    @login_required
    def api_like_post(post_id):
        post = CommunityPost.query.get_or_404(post_id)
        post.likes += 1
        db.session.commit()
        return jsonify({'ok': True, 'likes': post.likes})

    @app.route('/api/community/posts/<int:post_id>/ack', methods=['POST'])
    @login_required
    def api_ack_post(post_id):
        post = CommunityPost.query.get_or_404(post_id)
        post.acknowledgements += 1
        db.session.commit()
        return jsonify({'ok': True, 'acks': post.acknowledgements})

    # ════════════════════════════════════════
    # INCIDENT REPORTS
    # ════════════════════════════════════════
    @app.route('/api/reports', methods=['POST'])
    @login_required
    def api_create_report():
        data = request.get_json() or {}
        required = ['incident_type', 'severity', 'location', 'description']
        for f in required:
            if not data.get(f):
                return jsonify({'ok': False, 'error': f'{f} is required'}), 400
        report = IncidentReport(
            user_id=current_user.id,
            incident_type=data['incident_type'],
            severity=data['severity'],
            location=data['location'],
            latitude=data.get('latitude') or current_user.latitude,
            longitude=data.get('longitude') or current_user.longitude,
            description=data['description'],
            contact=data.get('contact') or current_user.phone,
        )
        db.session.add(report)
        db.session.commit()

        # If critical or high -> auto-create alert
        if data['severity'] in ('Critical', 'High'):
            alert = Alert(
                title=f"User-reported: {data['incident_type']}",
                description=data['description'],
                alert_type='critical' if data['severity'] == 'Critical' else 'warning',
                icon='🚨',
                location=data['location'],
                latitude=report.latitude,
                longitude=report.longitude,
                radius_km=5.0,
                source=f'Reported by {current_user.name}',
            )
            db.session.add(alert)
            db.session.commit()
            socketio.emit('new_alert', alert.to_dict(), namespace='/')

        socketio.emit('new_report', report.to_dict(), namespace='/')
        return jsonify({'ok': True, 'report': report.to_dict()})

    @app.route('/api/reports')
    @login_required
    def api_reports():
        reports = IncidentReport.query.filter_by(user_id=current_user.id)\
                  .order_by(IncidentReport.created_at.desc()).all()
        return jsonify({'ok': True, 'reports': [r.to_dict() for r in reports]})

    # ════════════════════════════════════════
    # EMERGENCY SOS
    # ════════════════════════════════════════
    @app.route('/api/emergency/sos', methods=['POST'])
    @login_required
    def api_sos():
        data = request.get_json() or {}
        log = EmergencyLog(
            user_id=current_user.id,
            user_name=current_user.name,
            latitude=data.get('latitude') or current_user.latitude,
            longitude=data.get('longitude') or current_user.longitude,
            city=data.get('city') or current_user.city,
            message=data.get('message') or 'SOS triggered',
            status='dispatched',
        )
        db.session.add(log)
        db.session.commit()

        # Broadcast critical alert to all users
        payload = {
            'user_name': current_user.name,
            'city': log.city,
            'latitude': log.latitude,
            'longitude': log.longitude,
            'time': log.created_at.isoformat(),
        }
        socketio.emit('sos_triggered', payload, namespace='/')

        return jsonify({
            'ok': True,
            'message': 'Emergency alert dispatched. NDRF has been notified.',
            'log': log.to_dict(),
            'emergency_numbers': {
                'police': '100',
                'fire': '101',
                'ambulance': '102',
                'ndrf': '108',
                'disaster': '112',
            }
        })

    # ════════════════════════════════════════
    # RESOURCES
    # ════════════════════════════════════════
    @app.route('/api/resources')
    @login_required
    def api_resources():
        res = Resource.query.order_by(Resource.id).all()
        return jsonify({'ok': True, 'resources': [r.to_dict() for r in res]})

    @app.route('/api/resources/<int:rid>')
    @login_required
    def api_resource(rid):
        r = Resource.query.get_or_404(rid)
        return jsonify({'ok': True, 'resource': r.to_dict()})

    # ════════════════════════════════════════
    # SETTINGS
    # ════════════════════════════════════════
    @app.route('/api/settings', methods=['POST'])
    @login_required
    def api_update_settings():
        data = request.get_json() or {}
        for field in ['push_notifications', 'sms_alerts', 'sound_alerts',
                      'share_location', 'alert_radius_km', 'language']:
            if field in data:
                setattr(current_user, field, data[field])
        db.session.commit()
        return jsonify({'ok': True, 'user': current_user.to_dict()})

    # ════════════════════════════════════════
    # MAP DATA
    # ════════════════════════════════════════
    @app.route('/api/map/data')
    @login_required
    def api_map_data():
        layer = request.args.get('layer', 'all')
        data = {'alerts': [], 'shelters': [], 'user': None}
        if current_user.latitude:
            data['user'] = {
                'lat': current_user.latitude,
                'lng': current_user.longitude,
                'name': current_user.name
            }
        if layer in ('all', 'alerts'):
            data['alerts'] = [a.to_dict() for a in Alert.query.filter_by(active=True).all()
                              if a.latitude and a.longitude]
        if layer in ('all', 'shelters'):
            data['shelters'] = [s.to_dict() for s in Shelter.query.all()
                                if s.latitude and s.longitude]
        return jsonify({'ok': True, 'data': data})

    # ════════════════════════════════════════
    # STATS
    # ════════════════════════════════════════
    @app.route('/api/stats')
    @login_required
    def api_stats():
        return jsonify({
            'ok': True,
            'stats': {
                'active_alerts': Alert.query.filter_by(active=True).count(),
                'critical_alerts': Alert.query.filter_by(active=True, alert_type='critical').count(),
                'open_shelters': Shelter.query.filter_by(status='open').count(),
                'community_posts': CommunityPost.query.count(),
            }
        })

    # ════════════════════════════════════════
    # SOCKET.IO
    # ════════════════════════════════════════
    @socketio.on('connect')
    def on_connect():
        emit('connected', {'ok': True})

    @socketio.on('disconnect')
    def on_disconnect():
        pass

    return app


if __name__ == '__main__':
    app = create_app()
    with app.app_context():
        db.create_all()
    socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)