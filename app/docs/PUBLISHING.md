# Building and releasing BRUXEON

All application data stays on the device. The Android, Windows and Linux packages contain the complete app and work offline.

## Local requirements

- Node.js 22 and npm
- Android: JDK 21 and Android Studio with the Android SDK
- Windows installer: build on Windows
- Linux AppImage: build on Linux

```sh
cd app
npm ci
npm test
npm run typecheck
npm run build
```

## Android

The `android/` native project is included. To refresh it after changing app code:

```sh
npm run android:sync
npx cap open android
```

Build a signed release APK in Android Studio, or use the GitHub release workflow described below. The package ID is `in.bruceleethehacker.bruxeon`.

## Windows and Linux

```sh
npm run dist:win    # on Windows: release/BRUXEON-*-Windows-Setup.exe
npm run dist:linux  # on Linux: release/BRUXEON-*-Linux.AppImage
```

Desktop packages are unsigned by default. Windows may show an unknown-publisher warning until you add a code-signing certificate. Linux users must make the AppImage executable before opening it.

## Automated GitHub releases

The repository-root workflow `.github/workflows/app-release.yml` runs on tags named `app-v*`, builds all three packages, and attaches them to the corresponding GitHub Release.

For an installable signed Android release APK, add these repository secrets under **Settings → Secrets and variables → Actions**:

- `ANDROID_KEYSTORE_BASE64`: base64-encoded upload keystore
- `ANDROID_KEYSTORE_PASSWORD`
- `ANDROID_KEY_ALIAS`
- `ANDROID_KEY_PASSWORD`

Keep a secure offline backup of the keystore. Losing it can prevent future updates.

Then push a tag:

```sh
git tag app-v1.0.0
git push origin app-v1.0.0
```

The workflow uploads:

- `BRUXEON-<tag>-Android.apk`
- `BRUXEON-<tag>-Windows-Setup.exe`
- `BRUXEON-<tag>-Linux.AppImage`

## Security note

BRUXEON has not been independently audited. This notice is also visible in the app's About screen.
