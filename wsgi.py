"""
WSGI configuration for PythonAnywhere deployment
This file is used by PythonAnywhere to run your Flask app
"""
import sys
import os

# Add your project directory to the sys.path
project_home = '/home/YOUR_USERNAME/SRSEVA_FR'
if project_home not in sys.path:
    sys.path.insert(0, project_home)

# Set environment variables for production
os.environ['FLASK_DEBUG'] = 'False'
os.environ['FLASK_SECRET_KEY'] = 'CHANGE_THIS_TO_A_RANDOM_SECRET_KEY'

# Import your Flask app
from app import app as application
