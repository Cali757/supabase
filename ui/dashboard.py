from typing import Any, Dict

from flask import Flask, abort, jsonify, render_template, request, send_file


def create_app(agent: Any, config: Dict[str, Any]) -> Flask:
    app = Flask(__name__, template_folder="templates", static_folder="static")

    @app.route("/")
    def index() -> str:
        return render_template(
            "index.html",
            app_name=config.get("app", {}).get("name", "Vy-Like Agent"),
            refresh_ms=config.get("ui", {}).get("refresh_interval_ms", 2000),
        )

    @app.route("/api/status")
    def status() -> Any:
        return jsonify(agent.get_status())

    @app.route("/api/tasks")
    def tasks() -> Any:
        return jsonify(agent.memory.list_tasks())

    @app.route("/api/actions")
    def actions() -> Any:
        return jsonify(agent.memory.list_actions())

    @app.route("/api/events")
    def events() -> Any:
        return jsonify(agent.memory.list_events())

    @app.route("/api/trigger", methods=["POST"])
    def trigger() -> Any:
        payload = request.get_json(silent=True) or {}
        instruction = (payload.get("instruction") or "").strip()
        auto_execute = payload.get("auto_execute")
        ok, message = agent.start_task(instruction, auto_execute=auto_execute)
        status_code = 200 if ok else 400
        return jsonify({"ok": ok, "message": message}), status_code

    @app.route("/api/screenshot")
    def screenshot() -> Any:
        status_data = agent.get_status()
        path = status_data.get("last_screenshot")
        if not path:
            abort(404)
        return send_file(path, mimetype="image/png")

    return app
