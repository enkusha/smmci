import type { Metadata } from 'next'
import Link from 'next/link'
import { ExtLink, LegalPage, List, Section } from '@/components/legal-page'
import { LEGAL } from '@/lib/legal'

export const metadata: Metadata = {
  title: 'Terms of Service · Social Media Monitoring',
  description: 'The terms for using SMMCI.',
}

export default function TermsOfServicePage() {
  return (
    <LegalPage
      title="Terms of Service"
      intro={`These Terms of Service ("Terms") govern your use of ${LEGAL.appName} at ${LEGAL.siteUrl} ("SMMCI", "the service"), operated by ${LEGAL.operator}. By creating an account or using the service you agree to these Terms and to our Privacy Policy. If you do not agree, do not use SMMCI.`}
    >
      <Section title="1. About the service">
        <p>SMMCI is an academic senior project that collects public YouTube comments for the videos and channels you choose, analyses their sentiment and aspects (Amharic, Romanized Amharic and English) and shows the results in dashboards, summaries and alerts. It is provided free of charge for demonstration, research and educational purposes.</p>
      </Section>

      <Section title="2. Your account">
        <List items={[
          'You must give a valid email address and keep your password secret. You are responsible for activity under your account.',
          'You must be at least 13 years old and meet the minimum age required by YouTube and by the law of your country.',
          'One person per account; do not share accounts or create accounts automatically.',
          'Tell us promptly if you suspect unauthorised use of your account.',
        ]} />
      </Section>

      <Section title="3. Acceptable use">
        <p>You agree not to:</p>
        <List items={[
          'use SMMCI to harass, track, profile or target individual commenters, or to discriminate against anyone;',
          'collect or use comments for spam, advertising lists, or any purpose that breaks the YouTube Terms of Service or applicable law;',
          'try to break, overload, probe or bypass the security of the service, or access other users’ data;',
          'use automated scripts to sign up or to send requests at unreasonable volume;',
          'reverse-engineer the service in order to build a competing service, or resell access to it.',
        ]} />
      </Section>

      <Section title="4. YouTube and Google">
        <p>
          SMMCI uses YouTube API Services. By using SMMCI you agree to be bound by the{' '}
          <ExtLink href="https://www.youtube.com/t/terms">YouTube Terms of Service</ExtLink>. Google&apos;s handling of data is described in the{' '}
          <ExtLink href="https://policies.google.com/privacy">Google Privacy Policy</ExtLink>. Connecting your own YouTube account is optional; you can disconnect it in Settings or at{' '}
          <ExtLink href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</ExtLink>. SMMCI is not endorsed by or affiliated with Google or YouTube.
        </p>
      </Section>

      <Section title="5. Content and data">
        <List items={[
          'Comments belong to their authors and are shown under the YouTube Terms of Service. You may use SMMCI’s analysis for your own monitoring and research.',
          'The workspaces, sources and settings you create remain yours. You give us permission to store and process them only to run the service for you.',
          <>How we handle personal information is explained in the <Link href="/privacy" className="text-cyan-700 underline">Privacy Policy</Link>.</>,
        ]} />
      </Section>

      <Section title="6. Accuracy of the analysis">
        <p>Sentiment and aspect results are produced automatically by machine-learning models and can be wrong, especially for sarcasm, mixed languages, slang and short comments. In our evaluation the model was correct on about 83% of a labelled test set. Treat the results as indicators, not facts, and do not make decisions about individuals based only on them.</p>
      </Section>

      <Section title="7. Availability and limits">
        <p>SMMCI runs on free hosting plans. It may be slow after periods of inactivity, unavailable at times, limited by YouTube API quotas, or changed or discontinued at any time, for example when the academic project ends. We may limit usage to keep the service available for everyone.</p>
      </Section>

      <Section title="8. Suspension and termination">
        <p>You may stop using SMMCI at any time and ask us to delete your account. We may suspend or delete accounts that break these Terms or put the service or other users at risk.</p>
      </Section>

      <Section title="9. Disclaimer and limitation of liability">
        <p>The service is provided &ldquo;as is&rdquo; and &ldquo;as available&rdquo;, without warranties of any kind. To the extent permitted by law, the project team is not liable for any indirect or consequential loss, or for decisions made using the analysis. Nothing in these Terms limits rights you have under law that cannot be limited.</p>
      </Section>

      <Section title="10. Changes to these Terms">
        <p>We may update these Terms. The version and effective date above will change, and if the change is significant we will ask you to accept the new Terms before you continue using SMMCI.</p>
      </Section>

      <Section title="11. Governing law and contact">
        <p>These Terms are governed by the laws of the Federal Democratic Republic of Ethiopia. Questions: <a href={`mailto:${LEGAL.contactEmail}`} className="text-cyan-700 underline">{LEGAL.contactEmail}</a>.</p>
      </Section>
    </LegalPage>
  )
}
