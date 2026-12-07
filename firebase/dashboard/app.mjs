import {initializeApp} from "firebase/app";
import {getAuth, GoogleAuthProvider, inMemoryPersistence, onAuthStateChanged,
        setPersistence, signInWithPopup, signOut} from "firebase/auth";
import {readReports, summarize} from "./stats.mjs";

const el = id => document.getElementById(id);
function add(parent, tag, label, className = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = label;
  parent.append(node);
  return node;
}
const regions = new Intl.DisplayNames(["ru"], {type:"region"});
const services = {network:"Сеть",login:"Вход в систему",firewall:"Брандмауэр",
  bluetooth:"Bluetooth",keyring:"Связка ключей",assistant:"Ассистент"};
const names = {country:"Страны",cpu:"Процессоры",ram:"Оперативная память",gpu:"Видеокарты",errors:"Сбои служб"};
const number = n => n.toLocaleString("ru");
function label(key, value) {
  if (key === "country") return regions.of(value) || value;
  if (key === "ram") return value + " ГиБ";
  if (key === "errors") return services[value] || value;
  return {Virtual:"Виртуальная",Other:"Другое"}[value] || value;
}
let rows = [], generation = 0, loaded;
function render() {
  const s = summarize(rows, Number(el("days").value), loaded);
  el("stamp").textContent = "По дате последнего отчёта · Обновлено " + new Date(loaded).toLocaleString("ru");
  el("empty").hidden = s.reports > 0;
  el("empty").textContent = rows.length ? "За этот период обновлений нет. Выберите другой период." :
    "Отчётов пока нет. Они появятся, когда пользователи включат отправку в разделе «Приватность» GeminiOS.";
  el("totals").replaceChildren();
  for (const [name, value, note] of [
    ["Отчёты", s.reports, "Анонимные ID"], ["Профили", s.profiles, "С согласия участников"],
    ["Установки", s.installations, "По отметке установщика"],
    ["Со сбоями", s.groups.errors.shared ? s.failed : "—", "Из " + number(s.groups.errors.shared) + " отчётов о службах"]
  ]) {
    const card = add(el("totals"), "article", "");
    add(card, "h2", name);
    add(card, "div", number(value), "value");
    add(card, "div", note, "note");
  }
  el("groups").replaceChildren();
  for (const [key, {shared, counts}] of Object.entries(s.groups)) {
    const card = add(el("groups"), "article", "");
    add(card, "h2", names[key]);
    add(card, "div", "Поделились · " + number(shared) + " из " + number(s.reports), "note");
    const entries = Object.entries(counts).sort((a,b) => b[1] - a[1]);
    if (!entries.length) add(card, "p", shared ? "Сбоев не зафиксировано" : "Нет данных");
    let target = card;
    entries.forEach(([value, count], i) => {
      if (i === 5) {
        target = add(card, "details", "");
        add(target, "summary", "Ещё " + number(entries.length - i));
      }
      const line = add(target,"div","","line");
      add(line,"span",label(key,value));
      add(line,"span",number(count) + " · " + (count/shared).toLocaleString("ru",{style:"percent",maximumFractionDigits:1}));
      const bar = add(target, "meter", "");
      bar.max = shared;
      bar.value = count;
      bar.setAttribute("aria-label",label(key,value));
    });
  }
  el("export").onclick = () => {
    const data = {asOf:new Date(loaded).toISOString(), days:Number(el("days").value), ...s};
    const a = document.createElement("a");
    a.download = "geminios-summary.json";
    a.href = URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:"application/json"}));
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  el("panel").hidden = false;
}
function clear() {
  generation++;
  rows = [];
  el("totals").replaceChildren();
  el("groups").replaceChildren();
  el("panel").hidden = true;
  el("export").onclick = null;
}
async function refresh(user) {
  clear();
  const current = generation;
  el("status").textContent = "Загружаем отчёты…";
  try {
    const data = await readReports(user);
    if (current !== generation) return;
    rows = data;
    loaded = Date.now();
    render();
    el("status").textContent = "";
  } catch (error) {
    if (current !== generation) return;
    el("status").textContent = error.message === "denied" ?
      "Доступ закрыт. Выйдите и выберите аккаунт владельца проекта." : "Не удалось получить данные. Войдите ещё раз.";
  }
}
async function init() {
  const config = await (await fetch("/__/firebase/init.json")).json();
  if (config.projectId !== "geminios-2fe8d") throw new Error("project");
  const auth = getAuth(initializeApp(config));
  await setPersistence(auth, inMemoryPersistence);
  const provider = new GoogleAuthProvider();
  provider.setCustomParameters({prompt:"select_account"});
  el("days").onchange = render;
  el("reload").onclick = () => refresh(auth.currentUser);
  el("logout").onclick = () => { clear(); return signOut(auth); };
  el("login").onclick = async () => {
    el("login").disabled = true;
    el("status").textContent = "";
    try { await signInWithPopup(auth,provider); }
    catch { el("status").textContent = "Вход не завершён. Разрешите всплывающие окна и повторите попытку."; }
    finally { el("login").disabled = false; }
  };
  onAuthStateChanged(auth, user => {
    clear();
    el("gate").hidden = !!user;
    el("logout").hidden = !user;
    el("login").disabled = false;
    el("status").textContent = "";
    if (user) refresh(user);
  });
}
init().catch(() => { el("status").textContent = "Не удалось подключиться к Firebase. Обновите страницу."; });
