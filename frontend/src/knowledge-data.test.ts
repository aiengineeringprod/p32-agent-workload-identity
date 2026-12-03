import { describe, expect, test } from "vitest";
import { glossary, quizzes, tools, trackNames } from "./knowledge-data";

describe("Check My Understanding content", () => {
  test("there are at least four tracks, each with at least seven questions", () => {
    expect(trackNames.length).toBeGreaterThanOrEqual(4);
    for (const track of trackNames) expect(quizzes[track].length).toBeGreaterThanOrEqual(7);
  });

  test("every question has a valid correct answer, unique options and an explanation", () => {
    for (const track of trackNames) {
      for (const question of quizzes[track]) {
        expect(question.options.length).toBeGreaterThanOrEqual(3);
        expect(new Set(question.options).size).toBe(question.options.length);
        expect(question.correct).toBeGreaterThanOrEqual(0);
        expect(question.correct).toBeLessThan(question.options.length);
        expect(question.explanation.length).toBeGreaterThan(20);
      }
    }
  });
});

describe("glossary and tools", () => {
  test("the glossary defines the identity and token terms the UI uses", () => {
    const terms = glossary.map(([term]) => term);
    for (const term of ["SPIFFE ID", "Audience (aud)", "Attestation", "Token non-disclosure", "Scope escalation"]) {
      expect(terms).toContain(term);
    }
  });

  test("each tool entry has a name, a description and a category", () => {
    for (const [name, description, category] of tools) {
      expect(name.length).toBeGreaterThan(3);
      expect(description.length).toBeGreaterThan(20);
      expect(category.length).toBeGreaterThan(2);
    }
  });
});
