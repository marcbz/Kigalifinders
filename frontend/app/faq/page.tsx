import type { Metadata } from "next";
import { fetchFaqsSafe } from "@/lib/server-api";
import { FAQSection } from "@/features/home/faq-section";
import { buildFaqPageJsonLd, pageOpenGraph } from "@/lib/seo-metadata";
import { SITE_DIFFERENTIATORS, SITE_DIFFERENTIATORS_SUMMARY } from "@/lib/site-defaults";

export const revalidate = 300;

const DIFFERENTIATOR_FAQ = {
  id: "static-what-makes-kigali-rent-different",
  question: "What makes Kigali Rent different from other Kigali property sites?",
  answer: `<p>${SITE_DIFFERENTIATORS_SUMMARY}</p><ul>${SITE_DIFFERENTIATORS.map(
    (d) => `<li><strong>${d.title}:</strong> ${d.desc}</li>`,
  ).join("")}</ul>`,
};

export const metadata: Metadata = {
  title: "Renting in Kigali: Frequently Asked Questions",
  description:
    "Answers to common questions about renting and buying property in Kigali: prices, neighbourhoods, deposits, viewings and furnished homes.",
  alternates: { canonical: "https://kigalirent.com/faq" },
  openGraph: pageOpenGraph({
    title: "Renting in Kigali: Frequently Asked Questions",
    url: "https://kigalirent.com/faq",
  }),
};

export default async function FAQPage() {
  const apiFaqs = await fetchFaqsSafe();
  const hasDifferentiatorFaq = apiFaqs.some((f) => /what makes kigali ?rent different/i.test(f.question));
  const faqs = hasDifferentiatorFaq ? apiFaqs : [DIFFERENTIATOR_FAQ, ...apiFaqs];
  const faqJsonLd = buildFaqPageJsonLd(faqs);

  return (
    <>
      {faqJsonLd && (
        <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: JSON.stringify(faqJsonLd) }} />
      )}
      <FAQSection faqs={faqs} headingLevel="h1" heading="Renting in Kigali: your questions answered" />
    </>
  );
}
