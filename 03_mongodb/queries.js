const visits = db.getSiblingDB("meditrack").medical_records;
const patient = NumberInt(process.env.MEDITRACK_PATIENT_ID || 1);

// M2 | Assigned reviewer: Mohamed Amin | Personal author: pending
function patientVisits() {
  return visits.find(
    { patient_id: patient },
    { _id: 0, visit_date: 1, specialty: 1, "diagnoses.code": 1 },
  ).sort({ visit_date: -1 });
}
const m2 = patientVisits().toArray();

// M3 | Assigned reviewer: Mohamed Amin | Personal author: pending
const m3 = visits.find({ "vitals.bp_systolic": { $gt: 140 } }, { _id: 0, appointment_id: 1, "vitals.bp_systolic": 1 })
  .sort({ appointment_id: 1 }).toArray();

// M4 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
const m4 = visits.find(
  { lab_results: { $elemMatch: { test: "HbA1c", value: { $gte: 6.5 } } } },
  { _id: 0, appointment_id: 1, lab_results: { $elemMatch: { test: "HbA1c", value: { $gte: 6.5 } } } },
).sort({ appointment_id: 1 }).toArray();

// M5 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
const m5 = visits.find(
  { "diagnoses.code": /^E11/ }, { _id: 0, appointment_id: 1, "diagnoses.code": 1 },
).sort({ appointment_id: 1 }).toArray();

// M6 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
const appointment = NumberInt(1);
const firstVisit = visits.findOne({ appointment_id: appointment }, { visit_date: 1 });
if (firstVisit === null) {
  throw new Error("Missing M6 demo appointment");
}
const followUp = new Date(firstVisit.visit_date.getTime() + 14 * 86400000);
const lab = { test: "LDL cholesterol", value: 118, unit: "mg/dL", ref_range: "<100", flag: "H" };
const change = visits.updateOne(
  { appointment_id: appointment, "lab_results.test": { $ne: lab.test } },
  { $push: { lab_results: lab }, $set: { follow_up_date: followUp } },
);
const m6 = visits.findOne(
  { appointment_id: appointment },
  { _id: 0, appointment_id: 1, follow_up_date: 1, lab_results: { $elemMatch: { test: lab.test } } },
);

// M7 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
const m7 = visits.find({ ecg: { $exists: true } }, { _id: 0, appointment_id: 1, ecg: 1 })
  .sort({ appointment_id: 1 }).toArray();

// M8 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
const indexName = "patient_visit_date";
const hadIndex = visits.getIndexes().some(index => index.name === indexName);
const baselineQuery = patientVisits();
if (hadIndex) baselineQuery.hint({ $natural: 1 });
const before = baselineQuery.explain("executionStats");
visits.createIndex({ patient_id: 1, visit_date: -1 }, { name: indexName });
const after = patientVisits().hint(indexName).explain("executionStats");

function stages(node) {
  if (!node || typeof node !== "object") return [];
  return [
    ...(typeof node.stage === "string" ? [node.stage] : []),
    ...Object.values(node).flatMap(stages),
  ];
}

function stats(plan) {
  const execution = plan.executionStats;
  return {
    returned: execution.nReturned, docs: execution.totalDocsExamined, keys: execution.totalKeysExamined,
    ms: execution.executionTimeMillis, stages: [...new Set(stages(execution.executionStages))],
  };
}

print("EVIDENCE " + JSON.stringify({
  M2: m2, M3: { count: m3.length, example: m3[0] }, M4: { count: m4.length, example: m4[0] },
  M5: { count: m5.length, example: m5[0] }, M6: { modified: change.modifiedCount, record: m6 },
  M7: { count: m7.length, example: m7[0] },
  M8: { hadIndex, before: stats(before), after: stats(after) },
}));
