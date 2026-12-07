import type { CapacitorConfig } from "@capacitor/cli";

const config: CapacitorConfig = {
  appId: "in.bruceleethehacker.bruxeon",
  appName: "BRUXEON",
  webDir: "dist/client",
  server: { androidScheme: "https" },
  android: { allowMixedContent: false },
};

export default config;
