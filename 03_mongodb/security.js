// Run with a MongoDB administrator on the isolated demo database.
const clinic = db.getSiblingDB("meditrack");

function ensureView(name, pipeline) {
  if (!clinic.getCollectionInfos({ name }).length) {
    clinic.createView(name, "medical_records", pipeline);
  }
}

function ensureRole(role, collection) {
  const definition = {
    privileges: [{ resource: { db: clinic.getName(), collection }, actions: ["find"] }],
    roles: [],
  };
  if (clinic.getRole(role)) {
    clinic.updateRole(role, definition);
  } else {
    clinic.createRole({ role, ...definition });
  }
}

function configureDemoUser(username, passwordKey, role) {
  const pwd = process.env[passwordKey];
  if (!pwd) return;
  const roles = [{ role, db: clinic.getName() }];
  if (clinic.getUser(username)) {
    clinic.updateUser(username, { pwd, roles });
  } else {
    clinic.createUser({ user: username, pwd, roles });
  }
}

// Clinical coordinators can read medical records. Individual doctors only receive their own view.
ensureRole("clinical_readonly", "medical_records");
configureDemoUser("demo_clinical", "MONGO_CLINICAL_PASSWORD", "clinical_readonly");

ensureView("research_visits", [
  {
    $project: {
      _id: 0, specialty: 1, visit_month: { $dateToString: { date: "$visit_date", format: "%Y-%m", timezone: "UTC" } },
      diagnosis_codes: "$diagnoses.code", lab_flags: "$lab_results.flag",
    },
  },
]);
ensureRole("research_readonly", "research_visits");
configureDemoUser("demo_research", "MONGO_RESEARCH_PASSWORD", "research_readonly");

// Demo doctor logins illustrate separate doctor scopes. A different authenticated doctor gets
// a different role. No doctor gets clinical_readonly or permission to read the source collection.
for (const doctorId of clinic.medical_records.distinct("doctor_id")) {
  const name = "doctor_" + doctorId + "_visits";
  ensureView(name, [{ $match: { doctor_id: doctorId } }]);
  ensureRole(name + "_readonly", name);
  if (Number(doctorId) === 1) {
    configureDemoUser("demo_doctor_1", "MONGO_DOCTOR_PASSWORD", name + "_readonly");
  }
}
