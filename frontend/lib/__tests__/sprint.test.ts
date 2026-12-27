import { netWords, sprintLabels, sprintPercent } from "../sprint";

const day = {
  today: 1, daily_goal: 5, week: 8, weekly_goal: 31, known: 102, goal: 140,
  starting_known: 100, pace_known: 105, deadline: "2027-02-01", needed_per_day: 2,
};

test("pace reflects net knowledge, independent of a busy day", () => {
  expect(sprintLabels({ ...day, today: 100 })).toMatchObject({
    pace: "3 behind", deadline: "Feb 1", remaining: 38,
  });
  expect(sprintLabels({ ...day, known: 105 }).pace).toBe("On pace");
  expect(sprintLabels({ ...day, known: 109 }).pace).toBe("4 ahead");
  expect(sprintLabels({ ...day, known: 143 })).toMatchObject({ pace: "Goal reached", remaining: 0 });
});

test("progress bars stay in bounds after a lapse or overshoot", () => {
  expect(sprintPercent(-5, 40)).toBe("0%");
  expect(sprintPercent(10, 40)).toBe("25%");
  expect(sprintPercent(45, 40)).toBe("100%");
});

test("net gains distinguish losses, no change and unavailable baselines", () => {
  expect([7, 0, -3, null, undefined].map(netWords)).toEqual(["+7", "0", "-3", "—", "—"]);
});
