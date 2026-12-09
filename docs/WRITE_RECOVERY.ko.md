# DBNavi 변경 감사 및 커밋 복구

v0.4.0-alpha.6은 새 합성 DB에만 적용합니다. 기존 alpha.4/5 샌드박스는
자동 변환하지 않습니다. SQLite는 init-write-demo로 새 파일을 생성하고,
PostgreSQL 16은 새 폐기용 dbnavi_test에 demo.sql 및 write-demo.sql을 순서대로 실행합니다.
기존 운영 DB에 적용하지 마십시오.

기존 SQLite/PostgreSQL 실행 가이드의 공통 옵션과 원본 draft 파일을 준비합니다.
커밋 후 로컬 응답/완료 기록이 유실된 경우 다음 명령을 사용합니다.

```powershell
python -m dbnavi apply-status @common --draft write-draft.json
python -m dbnavi reconcile-change @common --draft write-draft.json
python -m dbnavi write-history --change-state-db write-review.sqlite --limit 20
```

PostgreSQL도 해당 공통 JDBC 옵션과 pg-draft.json으로 동일 명령을 사용합니다.
복구 조회에는 쓰기 계정 비밀번호가 필요하지 않습니다.
MATCHED이고 상태가 APPLIED라면 정확히 일치한 원천 증적을 확인한 것입니다.
RECONCILED_COMMIT은 로컬 미확정 기록을 성공으로 조정했다는 의미입니다.
ABSENT 또는 MISMATCH이면 기존 미확정 상태를 유지합니다.
실제 행 값이 변경 후 값과 같아도 커밋 증거가 되지 않습니다.
APPLYING/COMMIT_UNKNOWN은 절대로 자동 재실행하지 않습니다.
finished_at은 복구 기록 시각일 수 있으며 DB의 실제 커밋 시각이 아닙니다.
로컬 이력은 원천과 자동 동기화되거나 위변조 방지되는 감사 시스템이 아닙니다.

Studio alpha.8에서는 별도 합성 변경 창의 이력 탭에서 원본 등록 초안을 지정해 같은 증적 확인 절차를 사용할 수 있습니다. [Studio 이력 가이드](STUDIO_HISTORY.ko.md)를 참고하십시오.
