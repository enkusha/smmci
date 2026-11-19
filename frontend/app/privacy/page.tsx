import type { Metadata } from 'next'
import { ExtLink, LegalPage, List, Section } from '@/components/legal-page'
import { LEGAL } from '@/lib/legal'

export const metadata: Metadata = {
  title: 'Privacy Policy · Social Media Monitoring',
  description: 'How SMMCI collects, uses, stores and protects your information.',
}

export default function PrivacyPolicyPage() {
  return (
    <LegalPage
      title="Privacy Policy"
      intro={`This Privacy Policy explains what information ${LEGAL.appName} ("SMMCI", "we", "us") collects, why, how it is protected, and the choices you have. SMMCI is an academic senior project operated by ${LEGAL.operator}. It analyses the sentiment of public YouTube comments in Amharic and English for brand monitoring. It is not a commercial service and we do not sell or rent personal information.`}
    >
      <Section title="1. Information we collect">
        <p><strong>Account information you give us.</strong> When you create an account: your name, email address and password. The password is stored only as a salted bcrypt hash; nobody, including us, can read it.</p>
        <p><strong>Security and session information.</strong> When you sign in we create a session and record its start time, last activity, your IP address and your browser&apos;s user-agent text, so you can see and sign out your devices under Profile → Active sessions. We also record sign-in attempts (email, IP address, time, success) to block password-guessing attacks.</p>
        <p><strong>Your workspace content.</strong> Workspace names, the YouTube video and channel links you add as sources, brand keywords and aspects, alert settings and the alerts generated for you.</p>
        <p><strong>Public YouTube comments.</strong> For the sources you add, SMMCI collects public comments through the official YouTube Data API: comment text, the commenter&apos;s public display name and channel ID, like count and publication time. These are already public on YouTube. We store them with the sentiment and aspect results our models compute.</p>
        <p><strong>Information from Google, only if you connect YouTube (optional).</strong> If you choose &ldquo;Connect YouTube&rdquo;, Google asks for your permission and then gives us your Google account email, name and profile picture, your YouTube channel ID and name, and an access token and refresh token. The permissions requested are <code>openid</code>, <code>email</code>, <code>profile</code> and <code>youtube.readonly</code> (read-only). SMMCI never posts, comments, uploads, deletes or changes anything on your YouTube account.</p>
        <p><strong>What we do not collect.</strong> No payment information, no advertising or analytics trackers, no location data, and no private messages.</p>
      </Section>

      <Section title="2. How we use information">
        <List items={[
          'To create and secure your account, keep you signed in, verify your email address and reset your password.',
          'To collect comments for the sources you add, analyse their sentiment and aspects, and show you dashboards, summaries and alerts.',
          'To identify the YouTube channel that represents your brand, if you connect one.',
          'To protect the service: detecting abuse, locking accounts after repeated failed sign-ins, and keeping an audit log of administrator actions.',
          'For the academic evaluation of the project, using aggregated results only (for example accuracy figures); individual accounts are never published.',
        ]} />
        <p>We do not use your information for advertising, and we do not use it to train general-purpose AI models.</p>
      </Section>

      <Section title="3. Google API Services: Limited Use">
        <p>
          SMMCI&apos;s use and transfer of information received from Google APIs adheres to the{' '}
          <ExtLink href="https://developers.google.com/terms/api-services-user-data-policy">Google API Services User Data Policy</ExtLink>, including the Limited Use requirements. Google user data is used only to provide the features described above, is not sold, is not used for advertising, is not transferred to others except as needed to run the service or required by law, and is not read by people except with your consent, for security purposes, or where required by law.
        </p>
        <p>
          SMMCI uses YouTube API Services. By using SMMCI&apos;s YouTube features you also agree to the{' '}
          <ExtLink href="https://www.youtube.com/t/terms">YouTube Terms of Service</ExtLink>, and Google&apos;s handling of data is described in the{' '}
          <ExtLink href="https://policies.google.com/privacy">Google Privacy Policy</ExtLink>.
        </p>
      </Section>

      <Section title="4. Cookies and browser storage">
        <p>SMMCI uses <strong>one essential cookie</strong>, named <code>session</code>. It contains only a random session identifier (no personal details), is marked <code>HttpOnly</code> and <code>Secure</code>, and expires after 7 days; the session also ends after 120 minutes without activity or when you sign out. Without it you cannot stay signed in.</p>
        <p>Your browser&apos;s local storage remembers three preferences: interface language, the selected workspace and whether the sidebar is collapsed. We use no advertising, analytics or third-party tracking cookies.</p>
      </Section>

      <Section title="5. Service providers that process data for us">
        <List items={[
          <><strong>Vercel</strong> hosts the website.</>,
          <><strong>Render</strong> hosts the application server (API).</>,
          <><strong>Neon</strong> hosts the PostgreSQL database (United States, AWS us-east-1).</>,
          <><strong>Brevo</strong> delivers verification and password-reset emails (receives your email address and the email content).</>,
          <><strong>Google / YouTube</strong> provide the YouTube Data API and, if you connect YouTube, Google sign-in.</>,
        ]} />
        <p>These providers process data only to provide their service to us and may store it on servers outside Ethiopia. The sentiment-analysis model runs on hardware operated by the project team; comments are not sent to any external AI service.</p>
      </Section>

      <Section title="6. Security">
        <List items={[
          'All connections use HTTPS/TLS encryption.',
          'Passwords are hashed with bcrypt; new passwords must pass a strength policy.',
          'Sessions are stored on the server and can be revoked; changing or resetting your password signs out your other devices.',
          'Requests from other websites are rejected (CSRF protection) and repeated failed sign-ins lock the account temporarily.',
          'Administrators can manage accounts but the system does not show them the content of your workspaces.',
        ]} />
        <p>No system is perfectly secure. If you believe your account has been compromised, change your password and contact us.</p>
      </Section>

      <Section title="7. How long we keep information">
        <List items={[
          'Account information and workspace content: until you delete them or ask us to delete your account.',
          'Collected comments and analysis results: while the source or workspace exists; deleting a workspace deletes them.',
          'Ended sessions and sign-in attempts: deleted automatically about 30 days after they end.',
          'Google tokens: deleted when you disconnect YouTube or delete your account.',
        ]} />
      </Section>

      <Section title="8. Your choices and rights">
        <List items={[
          <>See your active sessions and sign out devices in <strong>Profile</strong>; change your password there at any time.</>,
          <>Disconnect YouTube in <strong>Settings</strong>; this revokes our access token with Google. You can also remove SMMCI&apos;s access at <ExtLink href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</ExtLink>.</>,
          <>Ask for a copy of your data, a correction, or deletion of your account and its data by emailing <a href={`mailto:${LEGAL.contactEmail}`} className="text-cyan-700 underline">{LEGAL.contactEmail}</a>. We respond within 30 days.</>,
          'If a YouTube comment of yours appears in a workspace and you want it removed, contact us with the video link; deleting the comment on YouTube also removes it from future collections.',
        ]} />
      </Section>

      <Section title="9. Children">
        <p>SMMCI is not directed to children under 13 and we do not knowingly create accounts for them. Users must also meet the minimum age required by YouTube and by the law of their country.</p>
      </Section>

      <Section title="10. Changes to this policy">
        <p>If we change this policy we will update the version and effective date above. If the change is significant, we will ask you to accept the new version when you next sign in.</p>
      </Section>

      <Section title="11. Contact">
        <p>Questions or requests about privacy: <a href={`mailto:${LEGAL.contactEmail}`} className="text-cyan-700 underline">{LEGAL.contactEmail}</a>.</p>
      </Section>
    </LegalPage>
  )
}
