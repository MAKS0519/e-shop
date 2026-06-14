from flask import Flask
from flask_sqlalchemy import SQLAlchemy

db = SQLAlchemy()

def create_app():
    app = Flask(__name__)

    app.config['SQLALCHEMY_DATABASE_URI'] = 'postgresql+pg8000://postgres:ADMIN@localhost:5432/eshop_db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SECRET_KEY'] = 'dev-secret-key-123'
    db.init_app(app)

    from routes import main_bp
    app.register_blueprint(main_bp)

    return app
