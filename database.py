import os
import sys

if sys.platform == 'win32':
    os.environ['PGCLIENTENCODING'] = 'utf-8'

from database import create_app, db
from models import Category, Product, CartItem, Order, OrderItem, AuctionItem, Bid, User

app = create_app()

if __name__ == '__main__':
    with app.app_context():
        print("Створюємо таблиці в PostgreSQL...")
        db.create_all()

        # Автоматично створюємо адміна якщо його немає
        if not User.query.filter_by(username='admin').first():
            admin = User(username='admin', email='admin@eshop.ua', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
            print("✅ Адмін створений: login=admin / password=admin123")
        else:
            print("ℹ️  Адмін вже існує.")

    app.run(debug=True)
