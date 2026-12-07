// Only runs against the local emulator. Never use production credentials.
import fs from "node:fs";
import {initializeTestEnvironment, assertFails, assertSucceeds} from "@firebase/rules-unit-testing";
import {doc, getDoc, setDoc, deleteDoc} from "firebase/firestore";
const env = await initializeTestEnvironment({
  projectId: "demo-geminios",
  firestore: {host: "127.0.0.1", port: 8787, rules: fs.readFileSync(new URL("./firestore.rules", import.meta.url), "utf8")}
});
try {
  const ref = ctx => doc(ctx.firestore(), "aurora_reports", "test_owner");
  const account = (uid, provider="anonymous") => env.authenticatedContext(uid, {firebase:{sign_in_provider:provider}});
  const owner = ref(account("test_owner"));
  await assertFails(setDoc(ref(env.unauthenticatedContext()), {profile:true}));
  await assertFails(setDoc(ref(account("another")), {profile:true}));
  await assertFails(setDoc(ref(account("test_owner", "google.com")), {profile:true}));
  await assertSucceeds(setDoc(owner, {profile:true, installation:true, country:"UA", cpu:"Ryzen 7", ram:"16", gpu:"AMD 1234", errors:["network"]}));
  await assertSucceeds(setDoc(owner, {cpu:"Other"}));
  await assertFails(getDoc(owner));
  for (const bad of [{}, {profile:false}, {email:"invalid"}, {country:"Kyiv"}, {errors:["raw log"]}, {gpu:"serial"}, {ram:"4096"}])
    await assertFails(setDoc(owner, bad));
  await assertSucceeds(deleteDoc(owner));
  console.log("PASS: Firestore accepts only approved fields and anonymous owners.");
} finally {
  await env.cleanup();
}
