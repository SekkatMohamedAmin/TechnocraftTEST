# BEA Mobile

A French-language Flutter demo based on the Premium BEA Banking Figma Make prototype. The project includes Android, iOS, and web targets.

## Run locally

```sh
flutter pub get
flutter run
```

Select an available device, or run `flutter run -d chrome` for web.

## Demo flows

- Select **J’ai déjà un compte**, then enter any six digits or tap the Face ID icon to open the sample dashboard.
- Select **Commencer** to explore onboarding. The simulated verification code is **123456**. Use fictitious details in the form.
- The dashboard includes accounts, card controls, searchable transaction history, a profile, and simulated QR payments and transfers.

The app uses local sample data. Document and selfie buttons open the device camera. You can review a photo, retake it or cancel. Captures are local and do not verify identity. The QR payment screen reads the rear camera or a selected QR image on Android/iOS. The supported demo merchant payload is `BEA-DEMO:EL-AMIR:2500`. You can also tap **Essayer le QR de démo**. Entering the scanner does not create a payment.

Interface icons are from [Flaticon Uicons, Regular Rounded](https://www.flaticon.com/uicons). Credits appear in the demo profile and the license is bundled with the assets.

## Checks

```sh
flutter analyze
flutter test
flutter build web
```

## Connect to the team backend

Set `API_BASE_URL` when starting or building the app. This selects the connected banking flow. The two welcome buttons lead to development login. **Commencer** opens KYC after login and **J’ai déjà un compte** opens the wallet.

```sh
# Android emulator, when FastAPI runs on this Mac
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

For a physical device or another computer, substitute the development server’s reachable LAN address. For web, the server must allow the app origin through CORS, and secure storage requires HTTPS or localhost. Release builds require an HTTPS service. The local design preview runs with `flutter run` and no API URL.

FastAPI development authentication must be enabled for the two test identities, `user_a` and `user_b`. The client stores the issued bearer token in secure storage and returns to login on HTTP 401. The wallet reads the server’s DZD balance. KYC uses the server’s permitted next actions to submit allowlisted document and capture fixture references, run verification, and display all five component results. Dossier submission appears only when permitted. The payment form sends amount, currency, recipient reference and verification session ID. It displays the server’s biometric-evidence rejection when authorization is blocked.

Biometric login, SMS and banking operations in the design preview are simulations. The connected workflow uses the development endpoints available in the team’s FastAPI source. Live verification requires a reachable server and the backend team’s configured fixtures and models.
