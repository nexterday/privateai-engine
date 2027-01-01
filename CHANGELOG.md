# Changes

## 0.2.0 (2027-01-01)

- New task `word_notes`: puts the short notes of a teacher into sentences for the learner. It never gets the work of the learner, keeps each
  sentence beside its note, and marks those that may say something else. In a trial with 121 notes, `qwen2.5:7b` got 6 sentences wrong, of
  which 5 were marked. `qwen2.5:32b` got 1 wrong. `qwen2.5:3b` got about 38 wrong and is too small for this.
- A finished training is saved before the engine reports it. Before, a restart in that moment lost the model.
- A disk that fills up during a training no longer stops the trainings after it.

## 0.1.2 (2026-12-26)

- Small models write several sources in one mark, such as `[1, 3]` or `[2-5]`. `coach_entry` now names all of them, and the marks no
  longer stay behind in replies, study sheets, conversations and overviews.
- Test plan and project files.

## 0.1.1 (2026-12-24)

- `write_questions` has the model answer its multiple choice and true or false questions without the key, and takes out those it answers
  differently. The task now asks the model up to four times for a portion instead of twice, and the result says how many were `refused`.
- `write_questions` takes out questions that hold all words of their answer, mixes true and false statements, and leaves "The material
  states that" out of explanations for learners.
- `find_contradictions` understands ranges and limits, and no longer reports two passages that give the same values. It also understands a
  sentence such as "It is due on 12 June" after one that names the thing.

## 0.1.0 (2026-12-24)

- `GET /v1/status` and `POST /v1/tasks/{task}`, with a signed state, a highest number of steps for each task and an access key.
- The task `demo`, which shows how the interface works.
- The tasks `write_questions` and `check_questions` for exam questions. For true or false questions the model decides first which of the two
  it writes. When it wrote the statement first, it marked the wrong answer more often.
- The tasks `draft_feedback` and `draft_grading_form` for assignments, and `play_role`, `coach_entry` and `assess_practice` for practice
  conversations and logbooks.
- The tasks `take_notes`, `plan_video`, `write_scenes`, `plan_drawing`, `describe_clip` and `describe_picture` for videos, `find_chapters` for
  transcripts, and `language_partner` and `language_feedback` for speaking practice.
- The tasks `read_syllabus`, `plan_sections` and `plan_activities` for planning a course, and `draw_map` for concept maps.
- The task `find_contradictions`, which finds different dates, times, shares and numbers for the same thing in the texts of a course.
- The tasks `draft_reply` and `write_sheet`, which write a reply to a question and a study sheet from passages. They name figures that are
  not in the passages.
- The task `write_page`, which writes the text of a page from passages and names points they do not cover.
- The task `give_hints`, which points learners to gaps in a draft. It takes out passages to copy and results.
- The task `translate_texts`, which translates texts, keeps marks for links and formulas, and says which translations need a closer look.
- The task `explain_answer`, which finds out whether the passages lack the answer to a question or an answer overlooked it.
- The task `brief_class`, which says what a group may have misunderstood in a quiz, and `summarize_discussion`, which names the posts behind
  each statement and drops statements without any.
- The tasks `read_page`, which copies a page of handwriting with crossed-out lines and doubtful words marked, and `sort_pages`, which finds missing
  and double pages in a stack of exams.
- The task `suggest_points`, which suggests points for each criterion of a rubric or marking guide, with a passage of the answer and a reason. It
  marks points above the lowest without a passage as doubtful. Tried with 24 answers made on a computer, 72 criteria, one run: `qwen2.5:32b` 70 as
  expected (71 with rubric levels), `qwen2.5:7b` 66. None of the wrong ones was marked as doubtful. Never tried with real exams.
- The task `find_themes`, which finds the themes in what many people wrote and names the answers behind each one.
- The task `write_alt_text`, which describes a picture for people who do not see it.
- The task `group_texts`, which finds texts that are alike from the vectors of a search model.
- The video worker of Private AI for Moodle is now part of the engine. Its interface below `/videos` has not changed. The settings have new
  names that begin with `ENGINE_`, and an access key is required.
- At most 128 connections are open at the same time, so callers without a key cannot use up the memory.
- The log no longer holds messages of FFmpeg or Firefox. The caller still gets them.
- `POST /v1/trainings` trains a small model with checked questions and answers and tells whether it fits examples it has not seen better
  than before. It is off until a folder with models is set, and it has not been run with a real model yet.
