import { afterEach, describe, expect, it, vi } from "vitest";
import { saveBlob } from "@/lib/files";

type NativeWindow = Window & { Capacitor?: unknown };

afterEach(() => {
  delete (window as NativeWindow).Capacitor;
  vi.restoreAllMocks();
});

describe("Android file saving", () => {
  it("writes the encrypted file to cache and opens the native save/share sheet", async () => {
    const writeFile = vi.fn().mockResolvedValue({ uri: "file:///cache/BRUXEON/secret.txt.bxn" });
    const share = vi.fn().mockResolvedValue({});
    (window as NativeWindow).Capacitor = {
      isNativePlatform: () => true,
      Plugins: { Filesystem: { writeFile }, Share: { share } },
    };

    const blob = new Blob(["encrypted contents"], { type: "application/octet-stream" });
    await expect(saveBlob(blob, "secret.txt.bxn")).resolves.toBe("native");

    expect(writeFile).toHaveBeenCalledWith(expect.objectContaining({
      path: "BRUXEON/secret.txt.bxn",
      directory: "CACHE",
      recursive: true,
      data: Buffer.from("encrypted contents").toString("base64"),
    }));
    expect(share).toHaveBeenCalledWith({
      title: "secret.txt.bxn",
      url: "file:///cache/BRUXEON/secret.txt.bxn",
      dialogTitle: "Save encrypted file",
    });
  });

  it("explains when the installed app lacks the native file plugins", async () => {
    (window as NativeWindow).Capacitor = { isNativePlatform: () => true, Plugins: {} };

    await expect(saveBlob(new Blob(["data"]), "file.bxn")).rejects.toThrow("Native file saving is unavailable");
  });
});
