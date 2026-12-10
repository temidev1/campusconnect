from flask import Flask, render_template
from config import get_config
import os

def create_app():
    cfg = get_config()
    
    if hasattr(cfg, "validate"):
        cfg.validate()
        
    app = Flask(__name__, instance_relative_config=True)
    app.config.from_object(cfg)
    
    os.makedirs(app.instance_path, exist_ok=True)
    
    @app.route("/")
    def home():
        # Change this from a string to a render_template call
        return render_template("index.html")
        
    @app.route("/about")
    def about():
        return render_template("about.html")
        
    @app.route("/health")
    def health():
        return "ok"
        
    return app

app = create_app()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=app.config["DEBUG"])
