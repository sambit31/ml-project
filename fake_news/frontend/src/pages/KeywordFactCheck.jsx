
import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import {
  Search,
  ShieldCheck,
  ExternalLink,
  LoaderCircle,
  AlertCircle,
  FileSearch,
  ArrowLeft,
} from "lucide-react";

import Header from "../components/layout/Header";
import Footer from "../components/layout/Footer";
import { useAuth } from "../context/useAuth";
import { searchKeyword } from "../services/keywordSearchService";

export default function KeywordFactCheck() {
  const navigate = useNavigate();
  const { user, token } = useAuth();

  const [keyword, setKeyword] = useState("");
  const [result, setResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleSearch = async (event) => {
    event.preventDefault();

    const cleanKeyword = keyword.trim();

    if (cleanKeyword.length < 2) {
      setError("Please enter at least 2 characters.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);

    try {
      const response = await searchKeyword(cleanKeyword, token);
      setResult(response);
    } catch (err) {
      setError(
        err?.response?.data?.detail ||
          err?.message ||
          "Unable to complete the search. Please try again."
      );
    } finally {
      setLoading(false);
    }
  };

  // Separate direct and related fact-check reviews.
  const factChecks = result?.fact_checks || [];

  const directFactChecks = factChecks.filter(
    (item) => item.relevance === "DIRECT MATCH"
  );

  const relatedFactChecks = factChecks.filter(
    (item) => item.relevance === "RELATED MATCH"
  );

  const relevantFactChecks = [
    ...directFactChecks,
    ...relatedFactChecks,
  ];

  // Automatically generated evidence assessments from Model 2.
  const automaticEvidence =
    result?.evidence_analysis?.assessments || [];

  const getPredictionStyle = (value) => {
    const normalized = (value || "").toUpperCase();

    if (normalized === "SUPPORTS") {
      return "border-green-500/30 bg-green-500/10 text-green-300";
    }

    if (normalized === "REFUTES") {
      return "border-red-500/30 bg-red-500/10 text-red-300";
    }

    return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  };

  const getVerdictStyle = (value) => {
    const normalized = (value || "").toUpperCase();

    if (
      normalized.includes("FALSE") ||
      normalized.includes("REFUTED")
    ) {
      return "border-red-500/30 bg-red-500/10 text-red-300";
    }

    if (
      normalized.includes("TRUE") ||
      normalized.includes("SUPPORTED")
    ) {
      return "border-green-500/30 bg-green-500/10 text-green-300";
    }

    return "border-amber-500/30 bg-amber-500/10 text-amber-300";
  };

  return (
    <div className="min-h-screen bg-slate-950 text-white">
      <Header />

      <main className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
        {/* Back navigation */}
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="mb-7 inline-flex items-center gap-2 text-sm text-slate-400 transition hover:text-white"
        >
          <ArrowLeft size={16} />
          Go back
        </button>

        {/* Page heading */}
        <section className="mb-9">
          <div className="mb-4 flex items-center gap-3">
            <div className="rounded-xl border border-blue-500/20 bg-blue-500/10 p-3">
              <ShieldCheck className="text-blue-400" size={27} />
            </div>

            <div>
              <p className="text-xs font-bold uppercase tracking-widest text-blue-400">
                VerityAI · System 2
              </p>

              <h1 className="text-2xl font-bold sm:text-3xl">
                Keyword-Based Fact Checking
              </h1>
            </div>
          </div>

          <p className="max-w-3xl text-sm leading-7 text-slate-400">
            Search a claim or topic to discover previously published
            fact-check reviews, related news articles, and automatic
            evidence analysis.
          </p>
        </section>

        {/* Keyword search */}
        <section className="rounded-2xl border border-white/10 bg-slate-900/70 p-5 sm:p-7">
          <div className="mb-5 flex items-center gap-3">
            <FileSearch className="text-blue-400" size={22} />

            <h2 className="text-lg font-bold">
              Google Fact Check Search
            </h2>
          </div>

          <form onSubmit={handleSearch}>
            <label
              htmlFor="keyword"
              className="mb-2 block text-sm font-medium text-slate-300"
            >
              Enter an English keyword or claim
            </label>

            <div className="flex flex-col gap-3 sm:flex-row">
              <input
                id="keyword"
                type="text"
                value={keyword}
                onChange={(event) => setKeyword(event.target.value)}
                placeholder="Example: COVID-19 vaccines cause infertility"
                maxLength={300}
                className="min-w-0 flex-1 rounded-xl border border-white/10 bg-slate-950 px-4 py-3 text-sm text-white outline-none transition placeholder:text-slate-500 focus:border-blue-500"
              />

              <button
                type="submit"
                disabled={loading}
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-blue-600 px-6 py-3 text-sm font-bold text-white transition hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
              >
                {loading ? (
                  <>
                    <LoaderCircle className="animate-spin" size={18} />
                    Searching...
                  </>
                ) : (
                  <>
                    <Search size={18} />
                    Search
                  </>
                )}
              </button>
            </div>
          </form>

          <p className="mt-3 text-xs text-slate-500">
            {user
              ? "Your searches can be saved to your account."
              : "You can search without signing in. Sign in to save your searches."}
          </p>

          {!user && (
            <p className="mt-2 text-xs text-slate-500">
              <Link
                to="/login"
                className="font-semibold text-blue-400 hover:text-blue-300"
              >
                Sign in
              </Link>{" "}
              to access your saved search history.
            </p>
          )}

          {error && (
            <div className="mt-5 flex items-start gap-3 rounded-xl border border-red-500/20 bg-red-500/10 p-4 text-sm text-red-300">
              <AlertCircle size={18} className="mt-0.5 shrink-0" />
              {error}
            </div>
          )}
        </section>

        {/* Search results */}
        {result && (
          <section className="mt-9 space-y-7">
            {/* Search summary */}
            <div className="rounded-2xl border border-white/10 bg-slate-900/70 p-5 sm:p-7">
              <p className="text-xs font-bold uppercase tracking-widest text-blue-400">
                Search results for
              </p>

              <h2 className="mt-2 break-words text-xl font-bold text-white">
                {result.keyword || keyword}
              </h2>

              <p className="mt-3 text-sm text-slate-400">
                {result.total_results ?? factChecks.length} fact-check
                review(s) found.
              </p>

             {/* Final assessment */}
<div className="mt-6">
  <p className="mb-2 text-xs font-bold uppercase tracking-widest text-slate-400">
    Final Assessment
  </p>

  <span
    className={`inline-flex rounded-full border px-5 py-3 text-lg font-extrabold ${getVerdictStyle(
      result.final_verdict || "UNVERIFIED"
    )}`}
  >
    {result.final_verdict || "UNVERIFIED"}
  </span>

  <p className="mt-2 text-xs leading-5 text-slate-400">
    This assessment is based on available direct fact-check
    publisher ratings. It is not a guarantee of the claim's truth.
  </p>
</div>

{/* Publisher rating summary */}
{result.verdict && (
  <div className="mt-5">
    <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">
      Publisher Rating Summary
    </p>

    <span
      className={`inline-flex rounded-full border px-4 py-2 text-sm font-bold ${getVerdictStyle(
        result.verdict
      )}`}
    >
      {result.verdict}
    </span>
  </div>
)}

              <div className="mt-5 rounded-xl border border-amber-500/20 bg-amber-500/[0.06] p-4">
                <p className="text-xs leading-6 text-amber-300">
                  Important: These are previously published reviews
                  related to your search. They may discuss different
                  claims. Their ratings do not prove that your exact
                  wording is true or false. Always examine the original
                  fact-check before drawing a conclusion.
                </p>
              </div>
            </div>

            {/* Published fact-check reviews */}
            <div className="rounded-2xl border border-white/10 bg-slate-900/70 p-5 sm:p-7">
              <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h2 className="text-xl font-bold text-white">
                    Published Fact-Check Reviews
                  </h2>

                  <p className="mt-1 text-sm text-slate-400">
                    Results from the Google Fact Check Tools API.
                  </p>
                </div>

                <span className="rounded-full border border-blue-500/20 bg-blue-500/10 px-3 py-1.5 text-xs font-semibold text-blue-300">
                  {relevantFactChecks.length} relevant review(s)
                </span>
              </div>

              <div className="mb-5 flex flex-wrap gap-3 text-xs">
                <span className="rounded-full bg-green-500/10 px-3 py-1.5 text-green-300">
                  Direct: {directFactChecks.length}
                </span>

                <span className="rounded-full bg-blue-500/10 px-3 py-1.5 text-blue-300">
                  Related: {relatedFactChecks.length}
                </span>
              </div>

              {relevantFactChecks.length > 0 ? (
                <div className="space-y-4">
                  {relevantFactChecks.map((item, index) => (
                    <article
                      key={item.review_url || index}
                      className="rounded-xl border border-white/[0.08] bg-slate-950/70 p-4 sm:p-5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <span className="text-sm font-bold text-blue-300">
                          {item.publisher ||
                            item.fact_checker ||
                            "Unknown publisher"}
                        </span>

                        <span
                          className={`rounded-full border px-3 py-1 text-xs font-semibold ${
                            item.relevance === "DIRECT MATCH"
                              ? "border-green-500/30 bg-green-500/10 text-green-300"
                              : "border-blue-500/30 bg-blue-500/10 text-blue-300"
                          }`}
                        >
                          {item.relevance}
                        </span>
                      </div>

                      <h3 className="mt-4 text-base font-semibold leading-6 text-white">
                        {item.claim || "Claim unavailable"}
                      </h3>

                      {item.review_title && (
                        <p className="mt-2 text-sm text-slate-400">
                          Review: {item.review_title}
                        </p>
                      )}

                      <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                        <div>
                          <p className="text-xs text-slate-500">
                            Original publisher rating
                          </p>

                          <p className="mt-1 text-sm font-semibold text-amber-300">
                            {item.rating ||
                              item.textual_rating ||
                              item.publisher_rating ||
                              "Not available"}
                          </p>
                        </div>

                        {item.review_url && (
                          <a
                            href={item.review_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-2 text-sm font-semibold text-blue-400 transition hover:text-blue-300"
                          >
                            Read original review
                            <ExternalLink size={15} />
                          </a>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <div className="rounded-xl border border-white/10 bg-slate-950 p-5 text-sm text-slate-400">
                  No direct or related fact-check reviews were found.
                  This does not mean the claim is true or false.
                </div>
              )}
            </div>

            {/* Automatic evidence analysis */}
            {result.evidence_analysis && (
              <section className="rounded-2xl border border-emerald-400/20 bg-slate-900/80 p-5 sm:p-7">
                <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
                  <div>
                    <p className="text-xs font-bold uppercase tracking-wider text-emerald-400">
                      System 2 · Automatic Analysis
                    </p>

                    <h2 className="mt-2 text-xl font-bold text-white">
                      Extracted Evidence Assessments
                    </h2>
                  </div>

                  <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300">
                    {automaticEvidence.length} page(s) analyzed
                  </span>
                </div>

                <p className="mb-6 text-sm leading-7 text-slate-400">
                  Evidence is automatically extracted from published
                  fact-check pages and processed by the experimental
                  evidence relationship classifier.
                </p>

                {automaticEvidence.length > 0 ? (
                  <div className="space-y-4">
                    {automaticEvidence.map((item, index) => (
                      <article
                        key={`${item.review_url || "evidence"}-${index}`}
                        className="rounded-xl border border-white/[0.08] bg-slate-950/70 p-4 sm:p-5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <span className="text-sm font-bold text-blue-300">
                            {item.publisher || "Unknown publisher"}
                          </span>

                          <span className="rounded-full border border-slate-600 px-3 py-1 text-xs text-slate-300">
                            Publisher rating:{" "}
                            {item.publisher_rating || "Unavailable"}
                          </span>
                        </div>

                        <h3 className="mt-4 text-sm font-semibold leading-6 text-white">
                          {item.claim || "Claim unavailable"}
                        </h3>

                        {item.review_title && (
                          <p className="mt-2 text-xs text-slate-400">
                            Review: {item.review_title}
                          </p>
                        )}

                        <div className="mt-4 rounded-lg bg-slate-900 p-4">
                          <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                            Extracted evidence
                          </p>

                          <p className="mt-2 whitespace-pre-line text-sm leading-7 text-slate-300">
                            {item.evidence_excerpt ||
                              "No evidence excerpt available."}
                          </p>
                        </div>

                        <div className="mt-4 flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <p className="text-xs text-slate-500">
                              Model 2 prediction
                            </p>

                            <span
                              className={`mt-2 inline-flex rounded-full border px-3 py-1.5 text-xs font-bold ${getPredictionStyle(
                                item.prediction
                              )}`}
                            >
                              {item.prediction || "UNAVAILABLE"}
                            </span>
                          </div>

                          {item.review_url && (
                            <a
                              href={item.review_url}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="inline-flex items-center gap-2 text-sm font-semibold text-blue-400 hover:text-blue-300"
                            >
                              Read original review
                              <ExternalLink size={15} />
                            </a>
                          )}
                        </div>
                      </article>
                    ))}
                  </div>
                ) : (
                  <p className="rounded-xl bg-slate-950 p-4 text-sm text-slate-400">
                    No evidence pages could be extracted for this search.
                  </p>
                )}

                {result.evidence_analysis.extraction_errors?.length > 0 && (
                  <p className="mt-4 text-xs leading-6 text-slate-500">
                    Some pages could not be extracted. This can happen
                    when a publisher blocks automated access.
                  </p>
                )}

                <div className="mt-5 rounded-xl border border-amber-500/20 bg-amber-500/[0.06] p-4">
                  <p className="text-xs leading-6 text-amber-300">
                    {result.evidence_analysis.warning ||
                      "Experimental ML predictions have limited evaluation performance. They are not proof of a claim's truth. Publisher ratings and model predictions must be interpreted separately."}
                  </p>
                </div>
              </section>
            )}

            {/* Related news articles */}
            {result.news_articles?.length > 0 && (
              <section className="rounded-2xl border border-white/10 bg-slate-900/70 p-5 sm:p-7">
                <h2 className="mb-2 text-xl font-bold text-white">
                  Related News Articles
                </h2>

                <p className="mb-5 text-sm leading-7 text-slate-400">
                  These articles provide topic context. News articles
                  are not automatically verified evidence.
                </p>

                <div className="space-y-4">
                  {result.news_articles.map((article, index) => (
                    <article
                      key={article.url || index}
                      className="rounded-xl border border-white/[0.08] bg-slate-950/70 p-4"
                    >
                      <h3 className="font-semibold leading-6 text-white">
                        {article.title || "Untitled article"}
                      </h3>

                      {article.description && (
                        <p className="mt-2 text-sm leading-6 text-slate-400">
                          {article.description}
                        </p>
                      )}

                      <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
                        <span className="text-xs text-slate-500">
                          {article.source ||
                            article.publisher ||
                            "News source"}
                        </span>

                        {article.url && (
                          <a
                            href={article.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-2 text-sm font-semibold text-blue-400 hover:text-blue-300"
                          >
                            Read article
                            <ExternalLink size={15} />
                          </a>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              </section>
            )}
          </section>
        )}
      </main>

      <Footer />
    </div>
  );
}
