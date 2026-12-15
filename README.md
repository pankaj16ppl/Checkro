# FoodGuard (mobile app + backend)

## 1. Backend (Python)
    cd backend
    pip install -r requirements.txt        # Linux: also `sudo apt install libzbar0`
    export ANTHROPIC_API_KEY=your_key      # Windows: set ANTHROPIC_API_KEY=your_key
    uvicorn main:app --host 0.0.0.0 --port 8000

## 2. App (Expo, runs on your phone)
    cd app
    npm install
    npx expo install --fix
    # CHANGE: set API in App.js to your computer's IP, e.g. http://192.168.1.5:8000
    npx expo start        # scan the QR with the Expo Go app

## Where to edit
- backend/main.py  BRAND_DOMAINS: add brands and official domains
- backend/main.py  run_checks(): add or change checks
- app/App.js       API: your server address
