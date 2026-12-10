import { Benchmarks } from "@/components/site/Benchmarks";
import { Demos } from "@/components/site/Demos";
import { Faq } from "@/components/site/Faq";
import { Features } from "@/components/site/Features";
import { Footer } from "@/components/site/Footer";
import { Header } from "@/components/site/Header";
import { Hero } from "@/components/site/Hero";
import { HowItWorks } from "@/components/site/HowItWorks";
import { Install } from "@/components/site/Install";
import { Mcp } from "@/components/site/Mcp";

export default function Home() {
  return (
    <>
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-4 focus:top-4 focus:z-[60] focus:rounded-lg focus:bg-accent focus:px-4 focus:py-2">
        Skip to content
      </a>
      <Header />
      <main id="main">
        <Hero />
        <HowItWorks />
        <Demos />
        <Install />
        <Features />
        <Benchmarks />
        <Mcp />
        <Faq />
      </main>
      <Footer />
    </>
  );
}
