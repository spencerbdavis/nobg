import type { Metadata } from "next";
import Link from "next/link";
import Tool from "@/components/Tool";

// remove.bg closed its standalone website and self-serve API on December 1, 2026 (it now points to Canva).
// People searching "remove.bg alternative" want the tool itself, so the page opens with it.
export const metadata: Metadata = {
  title: { absolute: "remove.bg Alternative: Free, No Sign-Up | nobg" },
  description:
    "remove.bg closed on December 1, 2026. nobg removes image backgrounds free, at full resolution, with no sign-up or watermark, right in your browser. Same image_file API field.",
  alternates: { canonical: "/remove-bg-alternative" },
  openGraph: { title: "The free remove.bg alternative", description: "Full-resolution cutouts in your browser. No sign-up, no credits, no watermark.", url: "https://nobg.here/remove-bg-alternative" },
};

const FAQ: [string, string][] = [
  ["Did remove.bg shut down?", "remove.bg closed its standalone website and its self-serve API on December 1, 2026. Its background remover now lives inside Canva."],
  ["Is nobg free?", "Yes. The web tool is free with no account, no credits and no watermark, and downloads are full resolution."],
  ["Are my photos uploaded?", "Not when your browser supports WebGPU: the model runs on your own device. Otherwise the photo goes to the nobg server, is processed in memory and is discarded right away. Nothing is stored."],
  ["Can I replace the remove.bg API?", "nobg's REST API takes the image in the same multipart field, image_file, and the key in the same X-Api-Key header, so most scripts only need a new URL and key. Keys are invite-only for now."],
  ["Can I add a background color?", "Yes. After the cutout, pick a solid color or a blurred version of the original, then download it as a JPG; or download the transparent PNG."],
];

const LD = {
  "@context": "https://schema.org",
  "@type": "FAQPage",
  mainEntity: FAQ.map(([q, a]) => ({ "@type": "Question", name: q, acceptedAnswer: { "@type": "Answer", text: a } })),
};

const API = "https://api.nobg.here";

export default function RemoveBgAlternative() {
  return (
    <>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(LD) }} />
      <section className="mx-auto max-w-3xl px-5 pt-6 pb-8 text-center sm:pt-10">
        <p className="text-sm font-semibold text-accent">remove.bg closed on December 1, 2026</p>
        <h1 className="mt-2 font-display text-4xl leading-[1.05] font-extrabold tracking-tight sm:text-6xl">
          The free remove.bg alternative
        </h1>
        <p className="mx-auto mt-4 max-w-xl text-muted sm:text-lg">
          Drop a photo and get a clean transparent PNG in seconds. No sign-up, no credits, no watermark, full resolution.
        </p>
      </section>

      <Tool />

      <article className="mx-auto mt-20 max-w-3xl px-5 pb-10">
        <h2 className="font-display text-2xl font-extrabold">Switching from remove.bg</h2>
        <div className="mt-4 overflow-hidden rounded-xl border border-line text-sm">
          <table className="w-full">
            <tbody className="[&_td]:px-4 [&_td]:py-2.5 [&_tr]:border-t [&_tr]:border-line [&_tr:first-child]:border-t-0">
              <tr><td className="font-semibold">Price</td><td>Free, no credits</td></tr>
              <tr><td className="font-semibold">Account</td><td>None needed</td></tr>
              <tr><td className="font-semibold">Download size</td><td>Full resolution, transparent PNG</td></tr>
              <tr><td className="font-semibold">Watermark</td><td>None</td></tr>
              <tr><td className="font-semibold">Privacy</td><td>Runs on your device with WebGPU; otherwise processed in memory and discarded</td></tr>
              <tr><td className="font-semibold">Backgrounds</td><td>Transparent, solid color or blurred original</td></tr>
              <tr><td className="font-semibold">API</td><td>Same <code className="font-mono">image_file</code> field and <code className="font-mono">X-Api-Key</code> header (invite-only keys)</td></tr>
            </tbody>
          </table>
        </div>

        <h2 className="mt-12 font-display text-2xl font-extrabold">Moving a remove.bg API script</h2>
        <p className="mt-3 text-sm text-muted">
          Change the URL and the key. The upload field stays <code className="font-mono text-ink">image_file</code> and the response is the PNG.{" "}
          <Link href="/developers" className="text-accent underline">Full API reference</Link>.
        </p>
        <pre className="mt-3 overflow-x-auto rounded-xl bg-ink p-4 font-mono text-[13px] leading-relaxed text-paper">
          <code>{`curl -H "X-Api-Key: $NOBG_KEY" \\
  -F image_file=@photo.jpg \\
  ${API}/v1/remove -o photo-nobg.png`}</code>
        </pre>

        <h2 className="mt-12 font-display text-2xl font-extrabold">Questions</h2>
        <dl className="mt-4 space-y-5">
          {FAQ.map(([q, a]) => (
            <div key={q}>
              <dt className="font-semibold">{q}</dt>
              <dd className="mt-1 text-sm text-muted">{a}</dd>
            </div>
          ))}
        </dl>
      </article>
    </>
  );
}
