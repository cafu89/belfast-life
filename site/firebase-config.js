// Firebase settings for the shared "Together" tab (logins, swipes, Maybe list).
// These values are not secret: Firebase web config is designed to be public. Access is
// controlled by the security rules in firestore.rules, which only allow the emails below.
// Leave apiKey empty to run without logins (Together data then stays on each phone).
export const firebaseConfig = {
  apiKey: '',
  authDomain: '',
  projectId: '',
  appId: '',
};

export const allowedEmails = [];
