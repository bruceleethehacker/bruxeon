import { createFileRoute } from "@tanstack/react-router";
import { AlertTriangle, Terminal, ShieldCheck, WifiOff, Fingerprint, ExternalLink } from "lucide-react";
import { Screen } from "@/components/bx/Shell";
import { Card, Hud } from "@/components/bx/parts";

export const Route = createFileRoute("/about")({
  head: () => ({
    meta: [
      { title: "About BRUXEON" },
      { name: "description", content: "How BRUXEON protects your files, its .bxn format, the command-line tool, and its security status." },
      { property: "og:title", content: "About BRUXEON" },
      { property: "og:description", content: "Encrypt anything. Trust nothing." },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: About,
});

function About() {
  return (
    <Screen>
      <div className="mx-auto mt-4 max-w-xl space-y-4">
        <h1 className="text-[28px] font-bold leading-tight">Encrypt anything.<br /><span className="holo-text">Trust nothing.</span></h1>
        <Card className="flex items-center gap-3">
          <Fingerprint className="shrink-0 text-cyan" size={22} />
          <div className="min-w-0 flex-1">
            <Hud>AUTHOR</Hud>
            <p className="mt-1 text-[15px] font-medium">Veda Nishanth</p>
            <a href="https://www.bruceleethehacker.in" target="_blank" rel="noreferrer" className="mt-1 inline-flex items-center gap-1.5 break-all font-mono text-[11px] text-cyan hover:underline">
              www.bruceleethehacker.in <ExternalLink size={12} className="shrink-0" />
            </a>
          </div>
        </Card>
        <Card className="flex gap-3 border-pink/40">
          <AlertTriangle className="shrink-0 text-pink" size={20} />
          <div><Hud className="text-pink">SECURITY STATUS</Hud><p className="mt-1.5 text-[13px]">BRUXEON has <b>not been independently audited</b>. It uses well-reviewed primitives, but treat it accordingly for high-stakes secrets.</p></div>
        </Card>
        <Card className="flex gap-3">
          <WifiOff className="shrink-0 text-cyan" size={20} />
          <div><Hud>ON-DEVICE</Hud><p className="mt-1.5 text-[13px] text-mist">Everything runs on this device. No server ever sees your files, passwords or keys. Once installed, the app works offline.</p></div>
        </Card>
        <Card className="flex gap-3">
          <ShieldCheck className="shrink-0 text-lime" size={20} />
          <div><Hud>CRYPTOGRAPHY</Hud>
            <ul className="mt-1.5 space-y-1 font-mono text-[11px] text-mist">
              <li>Password → Argon2id (256 MiB, t=3, p=4)</li>
              <li>Public key → X25519 + ML-KEM-768 hybrid (FIPS 203)</li>
              <li>Payload → AES-256-GCM or ChaCha20-Poly1305</li>
              <li>1 MiB chunks, STREAM nonces, header-bound keys</li>
              <li>Output released only after full authentication</li>
            </ul>
          </div>
        </Card>
        <Card className="flex gap-3">
          <Terminal className="shrink-0 text-violet" size={20} />
          <div><Hud>COMMAND LINE</Hud>
            <p className="mt-1.5 text-[13px] text-mist">Same .bxn format as the BRUXEON CLI — files move freely between them.</p>
            <pre className="mt-2 overflow-x-auto rounded-xl bg-ink/70 p-3 font-mono text-[11px] text-cyan">{`git clone https://github.com/bruceleethehacker/bruxeon
cd bruxeon && sh install.sh
bruxeon encrypt report.pdf
bruxeon decrypt report.pdf.bxn`}</pre>
            <a href="https://github.com/bruceleethehacker/bruxeon" target="_blank" rel="noreferrer" className="mt-2 inline-block font-mono text-[11px] text-cyan hover:underline">github.com/bruceleethehacker/bruxeon ↗</a>
          </div>
        </Card>
        <p className="text-center font-mono text-[10px] text-mist">MIT licensed · format v1</p>
      </div>
    </Screen>
  );
}
