// Only runs against the local emulator. Never use production credentials.
import {createHash} from "node:crypto";
import fs from "node:fs";
import {initializeTestEnvironment, assertFails, assertSucceeds} from "@firebase/rules-unit-testing";
import {collection, getDocs, query, limit, doc, getDoc, setDoc, deleteDoc} from "firebase/firestore";
const env = await initializeTestEnvironment({
  projectId: "demo-geminios",
  firestore: {host: "127.0.0.1", port: 8787, rules: fs.readFileSync(new URL("./firestore.rules", import.meta.url), "utf8")}
});
try {
  await env.clearFirestore();
  const ref = ctx => doc(ctx.firestore(), "aurora_reports", "test_owner");
  const account = (uid, provider="anonymous") => env.authenticatedContext(uid, {firebase:{sign_in_provider:provider}});
  const owner = ref(account("test_owner"));
  await assertFails(setDoc(ref(env.unauthenticatedContext()), {profile:true}));
  await assertFails(setDoc(ref(account("another")), {profile:true}));
  await assertFails(setDoc(ref(account("test_owner", "google.com")), {profile:true}));
  await assertSucceeds(setDoc(owner, {profile:true, installation:true, country:"UA", cpu:"Ryzen 7", ram:"16", gpu:"AMD 1234", errors:["network"]}));
  await assertSucceeds(setDoc(owner, {cpu:"Other"}));
  await assertFails(getDoc(owner));
  const verified = (provider, email, verified=true) => env.authenticatedContext("reader",
    {email, email_verified: verified, firebase: {sign_in_provider: provider}}).firestore();
  const address = "owner@example.invalid";
  const admin = verified("google.com", address);
  const reports = db => getDocs(query(collection(db, "aurora_reports"), limit(500)));
  const acl = db => doc(db, "dashboard_access", "owner");
  await assertFails(reports(admin));
  await env.withSecurityRulesDisabled(async ctx => {
    await setDoc(acl(ctx.firestore()), {emailHash:createHash("sha256").update(address).digest("hex")});
  });
  await assertSucceeds(reports(admin));
  await assertFails(getDocs(collection(admin, "aurora_reports")));
  await assertFails(getDocs(query(collection(admin, "aurora_reports"), limit(501))));
  await assertFails(reports(verified("google.com", "other@example.invalid")));
  await assertFails(reports(verified("google.com", address, false)));
  await assertFails(reports(verified("anonymous", address)));
  await assertFails(reports(env.unauthenticatedContext().firestore()));
  await assertFails(getDoc(acl(admin)));
  await assertFails(setDoc(acl(admin), {emailHash:"attacker"}));
  await assertFails(getDoc(doc(admin,"aurora_reports","test_owner")));
  await assertFails(setDoc(doc(admin, "aurora_reports", "reader"), {profile:true}));
  for (const bad of [{}, {profile:false}, {email:"invalid"}, {country:"Kyiv"}, {errors:["raw log"]}, {gpu:"serial"}, {ram:"4096"}])
    await assertFails(setDoc(owner, bad));
  await assertSucceeds(deleteDoc(owner));
  console.log("PASS: Firestore checks consent fields, report ownership and dashboard privileges.");
} finally {
  await env.cleanup();
}
