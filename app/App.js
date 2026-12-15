import React, { useState, useEffect } from "react";
import { View, Text, Button, ScrollView, ActivityIndicator, Linking, StyleSheet } from "react-native";
import * as ImagePicker from "expo-image-picker";
import * as Speech from "expo-speech";
import AsyncStorage from "@react-native-async-storage/async-storage";

const API = "http://192.168.1.5:8000"; // CHANGE: your computer's IP address
const L = {
  en: { scan: "Scan a packet", food: "Check cooked food", hist: "History", back: "Back", report: "Report fake",
        speak: "Read aloud", verify: "Check with company", lang: "हिन्दी", note: "Estimate only, not a lab result." },
  hi: { scan: "पैकेट स्कैन करें", food: "बना हुआ खाना जांचें", hist: "इतिहास", back: "वापस", report: "नकली की शिकायत",
        speak: "सुनें", verify: "कंपनी से जांचें", lang: "English", note: "यह सिर्फ अनुमान है, लैब रिपोर्ट नहीं।" },
};
const COL = { green: "#2e7d32", yellow: "#f9a825", red: "#c62828" };
const ICON = { pass: "✅", fail: "❌", unknown: "❔" };

async function snap() {
  const p = await ImagePicker.requestCameraPermissionsAsync();
  if (!p.granted) return null;
  const r = await ImagePicker.launchCameraAsync({ quality: 0.7 });
  return r.canceled ? null : r.assets[0].uri;
}
async function post(path, uri) {
  const f = new FormData();
  f.append("image", { uri, name: "p.jpg", type: "image/jpeg" });
  return (await fetch(API + path, { method: "POST", body: f })).json();
}

export default function App() {
  const [lang, setLang] = useState("en");
  const [screen, setScreen] = useState("home");
  const [busy, setBusy] = useState(false);
  const [res, setRes] = useState(null);
  const [hist, setHist] = useState([]);
  const [portion, setPortion] = useState(1);
  const [msg, setMsg] = useState("");
  const t = L[lang];

  useEffect(() => { AsyncStorage.getItem("hist").then(v => v && setHist(JSON.parse(v))); }, []);

  async function run(kind) {
    const uri = await snap();
    if (!uri) return;
    setBusy(true); setMsg("");
    try {
      const r = await post(kind === "scan" ? "/scan" : "/food", uri);
      if (r.retake) { setMsg(r.retake); return; }
      setRes(r); setPortion(1); setScreen(kind);
      if (kind === "scan") {
        const h = [{ when: new Date().toLocaleString(), brand: r.data?.brand || "Unknown", v: r.en }, ...hist].slice(0, 30);
        setHist(h); AsyncStorage.setItem("hist", JSON.stringify(h));
      }
    } catch (e) { setMsg("Could not reach the server. Check the API address."); }
    finally { setBusy(false); }
  }

  async function report() {
    const f = new FormData();
    f.append("gtin", res.gtin || ""); f.append("brand", res.data?.brand || ""); f.append("note", "reported by user");
    await fetch(API + "/report", { method: "POST", body: f });
    setMsg("Thank you. Report sent.");
  }

  const back = <Button title={t.back} onPress={() => { setScreen("home"); setMsg(""); }} />;

  if (screen === "scan" && res) {
    const d = res.data || {}, n = d.nutrition_per_100g;
    const head = lang === "hi" ? res.hi : res.en;
    return (
      <ScrollView contentContainerStyle={s.box}>
        <View style={[s.banner, { backgroundColor: COL[res.color] }]}><Text style={s.big}>{head}</Text></View>
        <Text style={s.h}>{d.brand} {d.product}</Text>
        {res.checks.map((c, i) => <Text key={i} style={s.row}>{ICON[c.status]} {c.name}: {c.reason}</Text>)}
        {n && <Text style={s.row}>Per 100 g: {n.kcal} kcal, protein {n.protein_g} g, sugar {n.sugar_g} g, fat {n.fat_g} g</Text>}
        {d.verify_url && <Button title={t.verify} onPress={() => Linking.openURL(d.verify_url)} />}
        {d.verify_sms_number && <Button title={t.verify + " (SMS)"} onPress={() => Linking.openURL(`sms:${d.verify_sms_number}?body=${encodeURIComponent(d.verify_code || d.batch || "")}`)} />}
        <Button title={t.speak} onPress={() => Speech.speak(head, { language: lang === "hi" ? "hi-IN" : "en-IN" })} />
        <Button title={t.report} color="#c62828" onPress={report} />
        {!!msg && <Text style={s.row}>{msg}</Text>}
        {back}
      </ScrollView>
    );
  }
  if (screen === "food" && res) {
    return (
      <ScrollView contentContainerStyle={s.box}>
        <Text style={s.h}>{res.dish} ({res.portion})</Text>
        <Text style={s.big2}>{Math.round(res.kcal_low * portion)} to {Math.round(res.kcal_high * portion)} kcal</Text>
        <Text style={s.row}>Protein: {Math.round(res.protein_low * portion)} to {Math.round(res.protein_high * portion)} g</Text>
        <View style={s.line}>{[0.5, 1, 2].map(p => <Button key={p} title={`${p}x`} onPress={() => setPortion(p)} />)}</View>
        <Text style={s.row}>{t.note}</Text>
        {back}
      </ScrollView>
    );
  }
  if (screen === "hist") {
    return (
      <ScrollView contentContainerStyle={s.box}>
        {hist.map((h, i) => <Text key={i} style={s.row}>{h.when}: {h.brand} ({h.v})</Text>)}
        {back}
      </ScrollView>
    );
  }
  return (
    <View style={s.box}>
      <Button title={t.lang} onPress={() => setLang(lang === "en" ? "hi" : "en")} />
      <Button title={t.scan} onPress={() => run("scan")} />
      <Button title={t.food} onPress={() => run("food")} />
      <Button title={t.hist} onPress={() => setScreen("hist")} />
      {busy && <ActivityIndicator size="large" />}
      {!!msg && <Text style={s.row}>{msg}</Text>}
    </View>
  );
}

const s = StyleSheet.create({
  box: { padding: 20, paddingTop: 60, gap: 12 },
  banner: { padding: 24, borderRadius: 12 },
  big: { color: "#fff", fontSize: 26, fontWeight: "700" },
  big2: { fontSize: 28, fontWeight: "700" },
  h: { fontSize: 20, fontWeight: "600" },
  row: { fontSize: 16 },
  line: { flexDirection: "row", gap: 12 },
});
