// The few things that differ between the website and the Android / iPhone app.
import { Capacitor } from "@capacitor/core";

export const native = Capacitor.isNativePlatform() || import.meta.env.VITE_AS_PHONE_APP === "1";
export const server = native ? import.meta.env.VITE_SERVER || "" : "";
const TOKEN = "session", BELL = "morning-bell";

// The app lives outside the website, so it can't use the website's cookie. It keeps its own sign-in.
export const token = { get: () => localStorage.getItem(TOKEN), set: (v) => localStorage.setItem(TOKEN, v),
  clear: () => { localStorage.removeItem(TOKEN); localStorage.removeItem(BELL); } };

// The phone itself rings every morning, so it works without any notification server.
export async function ringEveryMorning(profile, ask = false) {
  if (!native || (!ask && !localStorage.getItem(BELL))) return;
  const { LocalNotifications } = await import("@capacitor/local-notifications");
  await LocalNotifications.cancel({ notifications: [{ id: 1 }] });
  if (!profile.brief_on) return;
  if (ask && (await LocalNotifications.requestPermissions()).display !== "granted") {
    throw new Error("Notifications are blocked. Allow them for this app in your phone's settings.");
  }
  const [hour, minute] = profile.brief_time.split(":").map(Number);
  await LocalNotifications.schedule({ notifications: [{ id: 1, title: "Your day is ready", body: "Tap to see your meetings and what's due.",
    schedule: { on: { hour, minute }, allowWhileIdle: true } }] });
  localStorage.setItem(BELL, "1");
}

export async function stopRinging() {
  if (!Capacitor.isNativePlatform()) return;
  const { LocalNotifications } = await import("@capacitor/local-notifications");
  await LocalNotifications.cancel({ notifications: [{ id: 1 }] });
}

// Phone apps can't download a file like a browser, so open the phone's share sheet instead.
export async function saveFile(blob, name) {
  if (!Capacitor.isNativePlatform()) {
    const url = URL.createObjectURL(blob);
    Object.assign(document.createElement("a"), { href: url, download: name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
    return;
  }
  const [{ Filesystem, Directory }, { Share }] = await Promise.all([import("@capacitor/filesystem"), import("@capacitor/share")]);
  const data = await new Promise((done) => { const r = new FileReader(); r.onload = () => done(r.result.split(",")[1]); r.readAsDataURL(blob); });
  const { uri } = await Filesystem.writeFile({ path: name, data, directory: Directory.Cache });
  await Share.share({ files: [uri] }).catch(() => {}); // closing the share sheet isn't a problem
}
