import os

# Tests run as APP_ENV=test so Settings does not require JWT_SECRET. Set before app imports.
os.environ["APP_ENV"] = "test"
