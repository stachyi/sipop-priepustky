# Dátový model – SIPOP Priepustky

Názvy tabuliek v DB majú prefix aplikácie (Django štandard), napr. `passes_pass`.

```mermaid
erDiagram
    User ||--o| Student : "profil žiaka"
    User ||--o{ Group : "vychovávateľ skupiny"
    Group ||--o{ Student : "má žiakov"
    Room ||--o{ Student : "býva"
    Student ||--o{ Pass : "žiada"
    Student ||--o{ HomeDeparture : "nahlási"
    Student ||--o{ StatusEvent : "história stavu"
    Pass ||--o{ StatusEvent : "dôvod zmeny"
    User ||--o{ Coverage : "zástup (grantee)"
    Group ||--o{ Coverage : "suplovaná skupina"
    Absence ||--o{ Coverage : "spustila auto-pridelenie"
    User ||--o{ Absence : "chýba"
    User ||--o{ PreferredSubstitute : "preferuje"
    Group ||--o{ AttendanceCheck : "večerná kontrola"
    AttendanceCheck ||--o{ AttendanceEntry : "snapshot"
    Student ||--o{ AttendanceEntry : ""
    Event }o--o{ Group : "pre skupiny"
    User ||--o{ Notification : ""
    User ||--o{ PushSubscription : ""
    User ||--o{ AuditLog : "účet / konajúci vychovávateľ"

    User {
        string username
        string first_name
        string last_name
        string email
        string role "student|educator|gatekeeper|staffroom|admin"
        string staffroom_pin "hash, voliteľný"
    }
    Group {
        string name
        fk educator "vlastný vychovávateľ"
    }
    Room {
        string number
    }
    Student {
        fk user
        fk group
        fk room "nullable"
    }
    Pass {
        fk student
        datetime valid_from
        datetime valid_to
        string destination "kam/čo"
        text note
        string status "pending|approved|rejected"
        string decision_reason
        fk decided_by
        datetime decided_at
        fk created_by
    }
    HomeDeparture {
        fk student
        date leave_date
        date return_date
        text note
        fk created_by
        datetime created_at
    }
    StatusEvent {
        fk student
        string status "in_dorm|on_pass|home|late|mismatch"
        string source "student|educator|gatekeeper|staffroom|system"
        string reason
        fk pass "nullable"
        fk home_departure "nullable"
        fk created_by "nullable (system)"
        fk acting_educator "nullable (zborovňa)"
        datetime created_at
    }
    Coverage {
        fk grantee "kto supluje"
        fk group
        datetime valid_from
        datetime valid_to
        string source "manual|auto|staffroom"
        fk absence "nullable"
        fk created_by
    }
    Absence {
        fk educator
        datetime start
        datetime end
        string note
        fk created_by
    }
    PreferredSubstitute {
        fk educator
        fk substitute
        int order
    }
    AttendanceCheck {
        fk group
        date date
        fk submitted_by
        datetime submitted_at
    }
    AttendanceEntry {
        fk check
        fk student
        string student_name "snapshot"
        string result "present|absent|home|on_pass"
        datetime pass_until "snapshot"
        string reason "snapshot"
    }
    Event {
        string kind "collective|action"
        string title
        date date
        time time
        string place
        m2m groups
        fk created_by
    }
    Notification {
        fk user
        string title
        string body
        string url
        datetime created_at
        datetime read_at
    }
    PushSubscription {
        fk user
        string endpoint
        string p256dh
        string auth
    }
    AuditLog {
        fk actor "prihlásený účet"
        fk acting_educator "vybraný v zborovni"
        string action
        string target
        json details
        datetime created_at
    }
```

## Zdôvodnenie odchýlok od návrhu tabuliek v zadaní

| Návrh v zadaní | Riešenie | Prečo |
|---|---|---|
| `users`, `students` | `User` (vlastný, s rolou) + `Student` (profil 1:1) | Prihlasovanie je spoločné pre všetky role, žiak má navyše skupinu a izbu. |
| `groups` | `Group` v app `accounts` (tabuľka `accounts_group`) | Nekoliduje s `auth.Group`, lebo Django oprávnenia cez auth skupiny nepoužívame. |
| `permissions/coverages` | jeden model `Coverage` | Zadanie chce jeden mechanizmus s `valid_from/valid_to` pre suplovanie aj poverenia. |
| `late`, `mismatch` | ukladajú sa ako `StatusEvent` so `source=system` | Pravidlo „stav = posledný event" platí bez výnimky; detekciu robí služba `detect_alerts()`. |
| `attendance_entries` | ukladá aj meno, „do kedy" a dôvod | Snapshot sa nesmie meniť, keď sa neskôr zmení priepustka alebo žiak. |
