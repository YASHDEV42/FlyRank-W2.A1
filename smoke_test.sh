#!/usr/bin/env bash
# smoke_test.sh - fire the same A1 requests at the API and check every status code.
# Usage: start the server (uvicorn main:app), then run:  bash smoke_test.sh
BASE=${BASE:-http://localhost:8000}
pass=0; fail=0

check() {  # check <expected status> <description> <curl args...>
  expected=$1; name=$2; shift 2
  status=$(curl -s -o /tmp/body -w "%{http_code}" "$@")
  if [ "$status" = "$expected" ]; then
    pass=$((pass + 1)); echo "PASS $status  $name"
  else
    fail=$((fail + 1)); echo "FAIL $status (expected $expected)  $name -> $(cat /tmp/body)"
  fi
}

JSON=(-H "Content-Type: application/json")

check 200 "reset to the 3 examples"   -X POST "$BASE/reset"
check 200 "list tasks"                "$BASE/tasks"
check 200 "get task 1"                "$BASE/tasks/1"
check 404 "get unknown id"            "$BASE/tasks/999"
check 400 "get non-integer id"        "$BASE/tasks/abc"
check 201 "create a task"             -X POST "$BASE/tasks" "${JSON[@]}" -d '{"title": "Smoke test"}'
check 400 "create with empty title"   -X POST "$BASE/tasks" "${JSON[@]}" -d '{"title": "  "}'
check 400 "create with no title"      -X POST "$BASE/tasks" "${JSON[@]}" -d '{}'
check 200 "mark task 4 done"          -X PUT "$BASE/tasks/4" "${JSON[@]}" -d '{"done": true}'
check 400 "update with empty body"    -X PUT "$BASE/tasks/4" "${JSON[@]}" -d '{}'
check 404 "update unknown id"         -X PUT "$BASE/tasks/999" "${JSON[@]}" -d '{"done": true}'
check 200 "filter done=true"          "$BASE/tasks?done=true"
check 200 "search milk"               "$BASE/tasks?search=milk"
check 200 "stats"                     "$BASE/stats"
check 204 "delete task 4"             -X DELETE "$BASE/tasks/4"
check 404 "delete it again"           -X DELETE "$BASE/tasks/4"

echo "----"; echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
