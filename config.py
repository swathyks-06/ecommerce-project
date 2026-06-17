import os

basedir = os.path.abspath(os.path.dirname(__file__))


class Config:
    # Secret key used for sessions and login security
    SECRET_KEY = 'change-this-secret-key-in-production'

    # MySQL database connection
    # Replace YOUR_PASSWORD_HERE with your actual MySQL root password.
    SQLALCHEMY_DATABASE_URI = 'mysql+pymysql://root:root@localhost/ecommerce_db'

    # To switch back to SQLite for quick testing, use this instead:
    # SQLALCHEMY_DATABASE_URI = 'sqlite:///' + os.path.join(basedir, 'database.db')

    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Folder where uploaded product images are stored
    UPLOAD_FOLDER = os.path.join(basedir, 'static', 'images')
