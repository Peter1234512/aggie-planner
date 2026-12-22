// RateMyProfessors links on the web: the checked profile from the API, otherwise a UC Davis search.
import test from "node:test";
import assert from "node:assert/strict";
import { rmpLink, RMP_SEARCH } from "../app/model.ts";

const professors = {
  "Benjamin Morris": {
    name: "Benjamin Morris",
    link: {
      name: "Benjamin Morris",
      status: "profile",
      url: "https://www.ratemyprofessors.com/professor/808206",
      label: "RateMyProfessors profile",
      note: "Profile checked by hand (Mathematics).",
    },
  },
  Albano: {
    name: "Albano",
    link: { name: "Albano", status: "search", url: RMP_SEARCH + "Albano", label: "Search RateMyProfessors", note: "" },
  },
};

test("a confirmed match links to the profile", () => {
  const link = rmpLink(professors, "Benjamin Morris");
  assert.equal(link.status, "profile");
  assert.equal(link.url, "https://www.ratemyprofessors.com/professor/808206");
});

test("an unknown name, in any subject, gets a UC Davis search", () => {
  const link = rmpLink(professors, "Jane Q. Roe");
  assert.equal(link.status, "search");
  assert.equal(link.label, "Search RateMyProfessors");
  assert.equal(link.url, "https://www.ratemyprofessors.com/search/professors/1073?q=Jane%20Q.%20Roe");
});

test("a surname alone stays a search", () => {
  assert.equal(rmpLink(professors, "Albano").status, "search");
  assert.equal(rmpLink(professors, "Morris").status, "search");
});

test("nobody listed gets no link", () => {
  for (const name of ["TBA", "Staff", "", undefined, null]) assert.equal(rmpLink(professors, name), null);
});
