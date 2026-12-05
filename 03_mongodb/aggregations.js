const visits = db.getSiblingDB("meditrack").medical_records;
const asOf = ISODate(process.env.MEDITRACK_AS_OF || new Date().toISOString());

// A1 | Assigned reviewer: Mohamed Amin | Personal author: pending
const a1 = visits.aggregate([
  {
    $match: {
      visit_date: { $lte: asOf },
      $expr: { $gte: ["$visit_date", { $dateSubtract: { startDate: asOf, unit: "month", amount: 6 } }] },
    },
  },
  { $group: { _id: "$patient_id", systolic: { $avg: "$vitals.bp_systolic" }, diastolic: { $avg: "$vitals.bp_diastolic" } } },
  { $sort: { systolic: -1, diastolic: -1, _id: 1 } },
]).toArray();

// A2 | Assigned reviewer: Abdallah Mostafa | Personal author: pending
const a2 = visits.aggregate([
  { $unwind: "$diagnoses" },
  { $group: { _id: { code: "$diagnoses.code", description: "$diagnoses.description" }, count: { $sum: 1 } } },
  { $sort: { count: -1, "_id.code": 1, "_id.description": 1 } },
  { $limit: 5 },
  { $project: { _id: 0, code: "$_id.code", description: "$_id.description", count: 1 } },
]).toArray();

// A3 | Assigned reviewer: Wafaa samir Aboudief | Personal author: pending
const a3 = visits.aggregate([
  { $unwind: "$lab_results" },
  { $match: { "lab_results.flag": "H" } },
  { $group: { _id: "$lab_results.test", results: { $sum: 1 }, patients: { $addToSet: "$patient_id" } } },
  { $project: { _id: 0, test: "$_id", results: 1, distinct_patients: { $size: "$patients" } } },
  { $sort: { results: -1, test: 1 } },
]).toArray();

print("EVIDENCE " + JSON.stringify({ A1: { patient_count: a1.length, leading: a1.slice(0, 3) }, A2: a2, A3: a3 }));
