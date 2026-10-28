from app import create_app
from app.upgrades import run_upgrades

app = create_app()

if __name__ == '__main__':
    with app.app_context():
        result = run_upgrades()
        if result['backup']:
            print(f'Datenbank aktualisiert, Sicherung: {result["backup"]}')
    app.run(debug=True)
