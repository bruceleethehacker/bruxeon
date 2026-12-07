// 256 short, distinct words for generated passphrases (8 bits each).
export const WORDS = "acid acorn agent alpha amber anchor angle apple april arch arctic atlas atom aura autumn axis bamboo banjo basil beacon bean berry birch bison blaze bloom bolt bonsai boreal bronze brook cabin cactus cairn camel canal candle canyon carbon cedar cello chalk cherry cider cinder cipher citrus clover cobalt comet coral cosmos cotton crane crater cricket crystal cubic cumin cyan dagger dahlia delta denim desert dew diesel dingo dolphin dune dusk eagle echo eclipse ember emerald engine epoch fable falcon fern ferry fig fjord flame flint flora fog forest fossil fox frost galaxy garnet gecko geyser ginger glacier glyph granite grape gravel grove gull harbor hazel helium heron hive honey horizon husky iceberg indigo iris island ivory jade jasper jelly jet juniper kayak kelp kernel kiwi koala lagoon lantern lapis larch laser lava lemon lily lime linen lotus lunar lynx magnet mango maple marble mesa meteor mint mirage mocha monsoon moss nebula neon nickel nimbus noble nomad nova oak oasis ocean olive onyx opal orbit orchid otter oxide panda papaya pebble pepper photon pine pixel plasma plum polar pollen poppy prism pulsar quartz quasar quill radar raven reef ripple river rocket rose ruby saffron sage salmon sapphire saturn shadow sierra silver sketch slate solar sonic spark spruce squid stone storm summit sunset swift tango tapir tempo thistle thunder tide tiger timber topaz torch tulip tundra turtle umber velvet violet vapor vector venus vortex walnut wasabi willow wind winter wolf xenon yak yarrow zebra zenith zephyr zinc zircon nine".split(" ");

export function generatePassphrase(n = 5): string {
  const r = crypto.getRandomValues(new Uint8Array(n));
  return Array.from(r, (b) => WORDS[b % WORDS.length]).join("-");
}

export interface Strength { score: 0 | 1 | 2 | 3 | 4; label: string; detail: string }
/** Rough entropy estimate; word-style passphrases are scored by word count. */
export function strength(pw: string): Strength {
  if (!pw) return { score: 0, label: "", detail: "" };
  const words = pw.split(/[\s\-_.]+/).filter((w) => /^[a-zA-Z]{3,}$/.test(w));
  let bits: number;
  let detail: string;
  if (words.length >= 3 && words.join("").length >= pw.replace(/[\s\-_.]/g, "").length - 2) {
    bits = words.length * 11; detail = `${words.length} words`;
  } else {
    let pool = 0;
    if (/[a-z]/.test(pw)) pool += 26; if (/[A-Z]/.test(pw)) pool += 26;
    if (/\d/.test(pw)) pool += 10; if (/[^a-zA-Z\d]/.test(pw)) pool += 32;
    const uniq = new Set(pw).size;
    bits = Math.min(pw.length, uniq * 1.5) * Math.log2(Math.max(pool, 2));
    detail = `${[...pw].length} characters`;
  }
  const score = bits >= 64 ? 4 : bits >= 44 ? 3 : bits >= 30 ? 2 : 1;
  const label = ["", "Weak", "Fair", "Strong", "Very strong"][score]!;
  return { score: score as Strength["score"], label, detail };
}
