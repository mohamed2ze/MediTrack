// M1 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
const fs = require("fs");
const fixture = JSON.parse(fs.readFileSync(process.env.MEDITRACK_VISITS, "utf8"));
const clinic = db.getSiblingDB("meditrack");
const validation = {
  $and: [
    {
      $jsonSchema: {
        bsonType: "object",
        required: ["appointment_id", "patient_id", "doctor_id", "visit_date", "specialty",
          "vitals", "diagnoses", "lab_results", "notes"],
        properties: {
          appointment_id: { bsonType: ["int", "long"] },
          patient_id: { bsonType: ["int", "long"] },
          doctor_id: { bsonType: ["int", "long"] },
          visit_date: { bsonType: "date" },
          specialty: { bsonType: "string" },
          vitals: {
            bsonType: "object",
            required: ["bp_systolic", "bp_diastolic", "heart_rate", "temperature", "weight_kg"],
            additionalProperties: { bsonType: ["int", "double", "decimal", "long"] },
          },
          diagnoses: {
            bsonType: "array",
            items: {
              bsonType: "object",
              required: ["code", "description"],
              properties: {
                code: { bsonType: "string", pattern: "^[A-Z][0-9][0-9](\\.[0-9A-Z]+)?$" },
                description: { bsonType: "string" },
              },
            },
          },
          lab_results: {
            bsonType: "array",
            items: {
              bsonType: "object",
              required: ["test", "value", "unit", "ref_range", "flag"],
              properties: {
                test: { bsonType: "string" },
                value: { bsonType: ["int", "long", "double", "decimal"] },
                unit: { bsonType: "string" },
                ref_range: { bsonType: "string" },
                flag: { enum: ["N", "H", "L"] },
              },
            },
          },
          notes: { bsonType: "string" },
          ecg: { bsonType: "object" },
          growth: { bsonType: "object" },
          skin_exam: { bsonType: "object" },
          follow_up_date: { bsonType: "date" },
        },
      },
    },
    { $or: [{ specialty: { $ne: "Cardiology" } }, { ecg: { $exists: true } }] },
    { $or: [{ specialty: { $ne: "Pediatrics" } }, { growth: { $exists: true } }] },
  ],
};

if (!clinic.getCollectionNames().includes("medical_records")) {
  clinic.createCollection("medical_records", { validator: validation });
}
const records = clinic.medical_records;
records.createIndex({ appointment_id: 1 }, { name: "visit_appointment_unique", unique: true });

const specialties = {
  Cardiology: { code: "I10", description: "Essential hypertension" },
  Pediatrics: { code: "J45.9", description: "Asthma, unspecified" },
  Endocrinology: { code: "E11.9", description: "Type 2 diabetes mellitus" },
  Dermatology: { code: "L20.9", description: "Atopic dermatitis, unspecified" },
};

function clinicalVisit(row) {
  const id = row.appointment_id;
  // Patients 1 and 2 deliberately get an older elevated reading. Patient 2's latest falls below H1.
  const hba1c = row.patient_id === 1 ? 7.4
    : row.patient_id === 2 ? (id < 50 ? 7.1 : 5.4)
    : 5.2 + (id % 19) / 10;
  const document = {
    appointment_id: NumberInt(id),
    patient_id: NumberInt(row.patient_id),
    doctor_id: NumberInt(row.doctor_id),
    visit_date: ISODate(row.visit_date),
    specialty: row.specialty,
    vitals: {
      bp_systolic: 108 + id % 52,
      bp_diastolic: 69 + id % 24,
      heart_rate: 63 + id % 30,
      temperature: 36.5 + id % 5 / 10,
      weight_kg: (row.specialty === "Pediatrics" ? 18 : 60) + id % 19,
    },
    diagnoses: [specialties[row.specialty]],
    lab_results: [
      { test: "HbA1c", value: hba1c, unit: "%", ref_range: "<5.7", flag: hba1c >= 5.7 ? "H" : "N" },
      { test: "Hemoglobin", value: 12 + id % 5, unit: "g/dL", ref_range: "12–16", flag: "N" },
      { test: "Fasting glucose", value: 76 + id % 47, unit: "mg/dL",
        ref_range: "70–99", flag: id % 47 > 23 ? "H" : "N" },
    ],
    notes: "Synthetic visit. Clinical details are for the DS 411 database demo.",
  };

  if (id % 13 === 0) {
    document.diagnoses.push({ code: "E78.5", description: "Hyperlipidemia, unspecified" });
  }
  if (row.specialty === "Cardiology") {
    document.ecg = { rhythm: "Sinus", pr_ms: 154 + id % 14 };
  } else if (row.specialty === "Pediatrics") {
    document.growth = { height_cm: 105 + id % 36, weight_percentile: 35 + id % 48 };
  } else if (row.specialty === "Dermatology") {
    document.skin_exam = { body_region: "Forearm", lesion_type: "Patch", surface_area_cm2: 2 + id % 4 };
  }
  return document;
}

const alreadySeeded = new Set(records.distinct("appointment_id").map(Number));
const pendingVisits = fixture.filter(row => !alreadySeeded.has(row.appointment_id)).map(clinicalVisit);
if (pendingVisits.length) {
  const written = records.insertMany(pendingVisits);
  if (!written.acknowledged || Object.keys(written.insertedIds).length !== pendingVisits.length) {
    throw new Error("M1 insertMany wrote an unexpected number of visits");
  }
}
print("EVIDENCE " + JSON.stringify({
  M1: { inserted: pendingVisits.length, visits: records.countDocuments(), patients: records.distinct("patient_id").length },
}));
