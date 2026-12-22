# System configuration

Last updated: YYYY-MM-DD
Last retro: none yet

The rituals read these values. Change them when you have the evidence to improve a setting or if
something isn't working for you, usually at a retro. Record each change in the log below.

## Parameters

| Parameter | Current | Default | Notes |
| --- | --- | --- | --- |
| focus_limit | 3 | 3 | Most tasks in focus at once. Add or remove a `## Slot N` heading in `FOCUS.md` if you change it |
| escalation_question_day | 3 | 3 | Days in focus before the stand-up starts asking questions |
| escalation_confront_day | 7 | 7 | Days in focus before the stand-up confronts |
| escalation_abandon_day | 14 | 14 | Days in focus, with no progress, before the stand-up asks whether to drop the task |
| standup_tone | direct | direct | One of: gentle, direct, confrontational |
| review_cadence | weekly | weekly | One of: weekly, fortnightly |
| retro_cadence | monthly | monthly | How often to review the system itself |
| workday_target_hours | — | — | Optional. Tracked hours a day you aim for, as an average |
| count_weekends | no | no | Whether Saturday and Sunday count as days in focus |
| standup_calendars | — | — | Optional. The calendars the stand-up may read, by name. None unless you list them |
| standup_mail | — | — | Optional. The mail accounts the stand-up may read: a short name will do, such as "work mail". None unless you list them. See "Calendar and mail" in the plugin's README first |
| use_git | yes | yes | Whether the task folder is a Git repository that the rituals commit to. Set by `init` |

## Conventions

Add your own here as you make them: a rule you and the assistant have agreed, with its date and
the reason.

## Change log

| Date | Parameter | From | To | Why |
| --- | --- | --- | --- | --- |
