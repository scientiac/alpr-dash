// All in-app help text in one place. Add an entry here and use <Help id="..."/> anywhere.
// Keep entries short: a title and one or two plain sentences.

export const HELP = {
  // ---------- sign-in ----------
  "signin": { title: "Signing in", text: "Use your Google account. The first time, an administrator has to approve you before you can see any data." },

  // ---------- dashboard ----------
  "dashboard": { title: "Dashboard", text: "A summary of everything recorded so far and what is being processed right now. Click a record to see its photos." },
  "stat.records": { title: "Vehicle records", text: "One record per vehicle that passed, from uploaded videos and cameras. Different plates counts each plate once." },
  "stat.recognized": { title: "Recognized", text: "The plate was read many times with high confidence. Read rate is the share of records whose plate was read at all." },
  "stat.review": { title: "Requires review", text: "A plate was read but the system is not fully sure. Open the record, compare the photo, and correct or confirm it." },
  "stat.unreadable": { title: "Unreadable plates", text: "A vehicle was seen but its plate was hidden, blurred or too far away. The vehicle photo is still kept." },

  // ---------- live ----------
  "live": { title: "Live view", text: "Shows the video being processed right now with boxes around vehicles (blue, with their tracking number) and plates (green when the reading is confirmed)." },
  "live.cameras": { title: "Cameras", text: "Network cameras processed continuously while switched on. If a stream drops, the system reconnects on its own." },
  "live.url": { title: "Camera address", text: "An RTSP or HTTP stream address from the camera's settings (e.g. rtsp://user:password@192.168.1.20/stream), or a number like 0 for a camera attached to the server." },
  "live.testset": { title: "Allow testset://", text: "Lets cameras replay the server's test videos in a loop, for trying the system without a real camera: testset:// plays all of them, testset://<folder> one folder. When off, such cameras cannot be added and do not run." },
  "live.profile": { title: "Model profile", text: "Which set of recognition models this camera uses, e.g. one trained for a particular country. Leave empty for the default." },

  // ---------- uploads ----------
  "uploads": { title: "Uploads", text: "Upload recorded traffic videos. They are processed one after another; each vehicle found becomes a record." },
  "uploads.profile": { title: "Model profile", text: "The set of models used to read plates. Pick the one made for the country of the plates in the video, or keep the default." },
  "uploads.drop": { title: "Video files", text: "Drop one or more files here or choose them. Each file is checked before it is accepted; damaged files are rejected with a reason." },
  "jobs.speed": { title: "Speed", text: "Frames processed per second. A 25 fps video at 10 fps takes about 2.5 times its length." },
  "jobs.video": { title: "Annotated video", text: "The processed video with every detection drawn on it, for checking the results." },

  // ---------- records ----------
  "records": { title: "Traffic records", text: "Every vehicle recorded, newest first. Search, filter, open a row for its photos and details, or export what you see as CSV." },
  "records.search": { title: "Search", text: "Type part of a plate (spaces and look-alike characters such as O and 0 do not matter). You can also type a colour, make, vehicle type or in/out." },
  "records.videotime": { title: "Video time", text: "Where in the video the vehicle first appears (minutes:seconds)." },
  "records.confidence": { title: "Confidence", text: "How sure the reader was about the plate, averaged over all its readings." },
  "records.status": { title: "Status", text: "Recognized: read reliably. Requires review: read but uncertain, please check. Unrecognized: no readable plate." },
  "records.export": { title: "Export CSV", text: "Downloads the records that match the current filters, for spreadsheets or reports." },
  "record.review": { title: "Correct a record", text: "The models can be wrong. Compare with the photos and fix any field: plate, status, type, colour, make or direction. Your name is saved, the models' first values are kept, and checked records can be exported to retrain the models." },
  "check": { title: "Check records", text: "Go through records one by one: look at the photo, fix anything the models got wrong, and press Enter to save and move to the next. Checked records are kept apart and can be exported as training data to improve the models. Shortcuts are listed under the form." },
  "check.strip": { title: "Queue", text: "The records around the current one. Green: approved, blue: fixed, amber: unreadable, dashed: skipped, red: failed or deleted. Click one to go back to it." },
  "records.checked": { title: "Checked", text: "Records a person has looked at and corrected or confirmed. Only these are used for training data by default." },
  "records.training": { title: "Training data", text: "A zip with plate crops and text (OCR), vehicle photos with plate boxes (detector) and vehicle labels, from the filtered records. Use it with the training notebook to improve the models." },
  "records.similar": { title: "Closest matches", text: "No plate matches your search exactly, so these are the most similar plates seen. Readings can be off by a character or two, so the car you are looking for may be among them." },
  "record.lists": { title: "Watchlist", text: "Blacklisted plates raise an alert whenever they are recorded again; whitelisted plates are marked as known." },

  // ---------- analytics ----------
  "analytics": { title: "Analytics", text: "Counts and trends for the records that match the filters. Use the date range to look at a period." },
  "analytics.read": { title: "Plates read", text: "Share of vehicles whose plate was read (recognized or requiring review)." },
  "analytics.confidence": { title: "Average confidence", text: "Average reading confidence of the plates that were read." },
  "analytics.speed": { title: "Processing speed", text: "Average frames per second of recent uploads." },
  "analytics.profiles": { title: "Model profiles", text: "Compare how well each set of models reads plates. Useful when trying a newly trained model." },

  // ---------- watchlist ----------
  "watchlist": { title: "Watchlist", text: "Blacklist plates to be alerted when they appear; whitelist known vehicles. Anyone can add a plate; administrators can remove one." },

  // ---------- models (admins) ----------
  "models": { title: "Models", text: "The recognition models installed and how they are grouped. Changing models here never needs a code change." },
  "models.profiles": { title: "Profiles", text: "A profile combines one plate detector, one plate reader and one vehicle detector (plus optional colour/make). Uploads and cameras choose a profile; the default is used otherwise." },
  "models.kinds": { title: "Model kinds", text: "Plate detector finds plates, OCR reads their characters, vehicle detector finds and classifies vehicles, colour/make describes them." },
  "models.install": { title: "Install a model", text: "Upload a .zip containing model.yaml and the model files. It is checked and loaded before it is accepted. See the Training and Swapping Models guide for how to make one." },

  // ---------- users (admins) ----------
  "users": { title: "Users", text: "Everyone who signed in with Google. New people wait here until you approve them." },
  "users.status": { title: "Status", text: "Pending: waiting for approval. Active: can use the system. Disabled: cannot sign in." },
  "users.admin": { title: "Administrator", text: "Administrators also manage users, cameras and models, and can delete records. Owner accounts are set when the system is installed and cannot be changed here." },
} as const

export type HelpId = keyof typeof HELP
