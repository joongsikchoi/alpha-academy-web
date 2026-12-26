-- 알파 아카데미 서비스 DB DDL (RDS MySQL 8.4, alpha-db, DB alpha, utf8mb4)
-- 원본: backend/app/models.py. 실제 생성은 init_db.py(create_all)로 하며 이 파일은 검토·보고서용.
CREATE DATABASE IF NOT EXISTS alpha CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE alpha;

CREATE TABLE admin_user (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(100) NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	`role` VARCHAR(20) NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email)
) ENGINE=InnoDB;

CREATE TABLE app_user (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	email VARCHAR(255) NOT NULL, 
	password_hash VARCHAR(100) NOT NULL, 
	nickname VARCHAR(50) NOT NULL, 
	google_sub VARCHAR(64), 
	consent_at DATETIME(6) NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	is_active BOOL NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (email), 
	UNIQUE (google_sub)
) ENGINE=InnoDB;

CREATE TABLE batch_run (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	job VARCHAR(50) NOT NULL, 
	started_at DATETIME(6) NOT NULL, 
	ended_at DATETIME(6), 
	status VARCHAR(10) NOT NULL, 
	row_count INTEGER, 
	message TEXT, 
	PRIMARY KEY (id)
) ENGINE=InnoDB;

CREATE INDEX ix_batch_run_job ON batch_run (job);

CREATE TABLE daily_price (
	code VARCHAR(6) NOT NULL, 
	date DATE NOT NULL, 
	open DOUBLE NOT NULL, 
	high DOUBLE NOT NULL, 
	low DOUBLE NOT NULL, 
	close DOUBLE NOT NULL, 
	volume BIGINT NOT NULL, 
	PRIMARY KEY (code, date)
) ENGINE=InnoDB;

CREATE INDEX ix_daily_price_date ON daily_price (date);

CREATE TABLE diagnosis_item (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	sort_order INTEGER NOT NULL, 
	question TEXT NOT NULL, 
	options JSON NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB;

CREATE INDEX ix_diagnosis_item_updated_at ON diagnosis_item (updated_at);

CREATE TABLE disclosure (
	rcept_no VARCHAR(14) NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	corp_name VARCHAR(100) NOT NULL, 
	title VARCHAR(300) NOT NULL, 
	rcept_date DATE NOT NULL, 
	url VARCHAR(300) NOT NULL, 
	PRIMARY KEY (rcept_no)
) ENGINE=InnoDB;

CREATE INDEX ix_disclosure_code ON disclosure (code);
CREATE INDEX ix_disclosure_rcept_date ON disclosure (rcept_date);

CREATE TABLE glossary_term (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	term VARCHAR(100) NOT NULL, 
	definition TEXT NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (term)
) ENGINE=InnoDB;

CREATE INDEX ix_glossary_term_updated_at ON glossary_term (updated_at);

CREATE TABLE handoff_file (
	batch_key VARCHAR(200) NOT NULL, 
	kind VARCHAR(10) NOT NULL, 
	as_of DATE NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	row_count INTEGER NOT NULL, 
	flagged INTEGER NOT NULL, 
	message TEXT, 
	loaded_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (batch_key)
) ENGINE=InnoDB;

CREATE TABLE index_daily (
	index_code VARCHAR(10) NOT NULL, 
	date DATE NOT NULL, 
	close DOUBLE NOT NULL, 
	change_pct DOUBLE, 
	open DOUBLE, 
	high DOUBLE, 
	low DOUBLE, 
	volume BIGINT, 
	PRIMARY KEY (index_code, date)
) ENGINE=InnoDB;

CREATE TABLE stock_financial (
	code VARCHAR(6) NOT NULL,
	year INTEGER NOT NULL,
	rcept_date DATE NOT NULL,
	fs_div VARCHAR(3) NOT NULL,
	revenue DOUBLE,
	assets DOUBLE,
	capex DOUBLE,
	ppe DOUBLE,
	operating_income DOUBLE,
	net_income DOUBLE,
	liabilities DOUBLE,
	equity DOUBLE,
	dps DOUBLE,
	fy_end DATE,
	PRIMARY KEY (code, year)
) ENGINE=InnoDB;

CREATE TABLE stock_metric (
	code VARCHAR(6) NOT NULL,
	date DATE NOT NULL,
	marcap DOUBLE NOT NULL,
	shares BIGINT NOT NULL,
	per DOUBLE,
	pbr DOUBLE,
	bps DOUBLE,
	PRIMARY KEY (code, date)
) ENGINE=InnoDB;

CREATE TABLE market_summary (
	date DATE NOT NULL, 
	payload JSON NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (date)
) ENGINE=InnoDB;

CREATE INDEX ix_market_summary_updated_at ON market_summary (updated_at);

CREATE TABLE persona (
	id VARCHAR(20) NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	track VARCHAR(20) NOT NULL, 
	org VARCHAR(100) NOT NULL, 
	tagline VARCHAR(200) NOT NULL, 
	bio TEXT NOT NULL, 
	philosophy TEXT NOT NULL, 
	data_note TEXT, 
	image_key VARCHAR(200), 
	card_image_key VARCHAR(200), 
	profile_vector JSON NOT NULL, 
	learning_path JSON NOT NULL, 
	sort_order INTEGER NOT NULL, 
	is_visible BOOL NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB;

CREATE INDEX ix_persona_updated_at ON persona (updated_at);

CREATE TABLE stock (
	code VARCHAR(6) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	market VARCHAR(10) NOT NULL, 
	sector VARCHAR(50), 
	corp_code VARCHAR(8), 
	is_listed BOOL NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (code)
) ENGINE=InnoDB;

CREATE INDEX ix_stock_name ON stock (name);
CREATE INDEX ix_stock_updated_at ON stock (updated_at);

CREATE TABLE ai_content (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	kind VARCHAR(20) NOT NULL, 
	persona_id VARCHAR(20), 
	code VARCHAR(6), 
	item_key VARCHAR(100) NOT NULL, 
	as_of DATE NOT NULL, 
	batch_key VARCHAR(200) NOT NULL, 
	payload JSON NOT NULL, 
	admin_payload JSON, 
	check_status VARCHAR(10) NOT NULL, 
	check_result JSON, 
	status VARCHAR(10) NOT NULL, 
	reviewed_by BIGINT, 
	reviewed_at DATETIME(6), 
	review_note VARCHAR(500), 
	published_at DATETIME(6), 
	created_at DATETIME(6) NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_ai_content_item UNIQUE (kind, persona_id, code, item_key, as_of), 
	FOREIGN KEY(persona_id) REFERENCES persona (id), 
	FOREIGN KEY(reviewed_by) REFERENCES admin_user (id)
) ENGINE=InnoDB;

CREATE INDEX ix_ai_content_batch_key ON ai_content (batch_key);
CREATE INDEX ix_ai_content_updated_at ON ai_content (updated_at);
CREATE INDEX ix_ai_content_lookup ON ai_content (kind, status, as_of);
CREATE INDEX ix_ai_content_code ON ai_content (code, kind, status);

CREATE TABLE audit_log (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	admin_id BIGINT, 
	action VARCHAR(50) NOT NULL, 
	target VARCHAR(200) NOT NULL, 
	detail JSON, 
	at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(admin_id) REFERENCES admin_user (id)
) ENGINE=InnoDB;

CREATE INDEX ix_audit_log_at ON audit_log (at);

CREATE TABLE basket_item (
	user_id BIGINT NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	weight DOUBLE NOT NULL, 
	PRIMARY KEY (user_id, code), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(code) REFERENCES stock (code)
) ENGINE=InnoDB;

CREATE TABLE lesson (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	category VARCHAR(20) NOT NULL, 
	course_key VARCHAR(30), 
	persona_id VARCHAR(20), 
	title VARCHAR(200) NOT NULL, 
	summary VARCHAR(500) NOT NULL, 
	body_md TEXT NOT NULL, 
	minutes INTEGER NOT NULL, 
	sort_order INTEGER NOT NULL, 
	is_published BOOL NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(persona_id) REFERENCES persona (id)
) ENGINE=InnoDB;

CREATE INDEX ix_lesson_updated_at ON lesson (updated_at);
CREATE UNIQUE INDEX ux_lesson_course_key ON lesson (course_key);

CREATE TABLE note (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	client_ref VARCHAR(36) NOT NULL, 
	code VARCHAR(6), 
	persona_id VARCHAR(20), 
	body TEXT NOT NULL, 
	order_id BIGINT, 
	created_at DATETIME(6) NOT NULL, 
	review_due DATE NOT NULL, 
	review_body TEXT, 
	reviewed_at DATETIME(6), 
	PRIMARY KEY (id), 
	UNIQUE (user_id, client_ref), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(code) REFERENCES stock (code), 
	FOREIGN KEY(persona_id) REFERENCES persona (id)
) ENGINE=InnoDB;

CREATE INDEX ix_note_user_id ON note (user_id);

CREATE INDEX ix_note_order_id ON note (order_id);

CREATE TABLE user_diagnosis (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	client_ref VARCHAR(36) NOT NULL, 
	answers JSON NOT NULL, 
	similarity JSON NOT NULL, 
	top_persona VARCHAR(20) NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, client_ref), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(top_persona) REFERENCES persona (id)
) ENGINE=InnoDB;

CREATE INDEX ix_user_diagnosis_user_id ON user_diagnosis (user_id);

CREATE TABLE user_event (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	client_ref VARCHAR(36) NOT NULL, 
	type VARCHAR(30) NOT NULL, 
	target VARCHAR(100), 
	props JSON, 
	occurred_at DATETIME(6) NOT NULL, 
	received_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, client_ref), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE INDEX ix_user_event_user_id ON user_event (user_id);
CREATE INDEX ix_user_event_received_at ON user_event (received_at);

CREATE TABLE vt_account (
	user_id BIGINT NOT NULL, 
	initial_cash BIGINT NOT NULL, 
	cash DOUBLE NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (user_id), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE vt_holding (
	user_id BIGINT NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	qty INTEGER NOT NULL, 
	avg_price DOUBLE NOT NULL, 
	PRIMARY KEY (user_id, code), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(code) REFERENCES stock (code)
) ENGINE=InnoDB;

CREATE TABLE vt_order (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	client_ref VARCHAR(36) NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	side VARCHAR(4) NOT NULL, 
	qty INTEGER NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	reject_reason VARCHAR(200), 
	memo TEXT, 
	fill_date DATE NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	UNIQUE (user_id, client_ref), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(code) REFERENCES stock (code)
) ENGINE=InnoDB;

CREATE INDEX ix_vt_order_fill_date ON vt_order (fill_date);
CREATE INDEX ix_vt_order_user_id ON vt_order (user_id);
CREATE INDEX ix_vt_order_status ON vt_order (status);

CREATE TABLE lesson_progress (
	user_id BIGINT NOT NULL, 
	lesson_id BIGINT NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	pages JSON, 
	last_position VARCHAR(20), 
	completed_at DATETIME(6), 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (user_id, lesson_id), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(lesson_id) REFERENCES lesson (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE TABLE quiz (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	lesson_id BIGINT NOT NULL, 
	question TEXT NOT NULL, 
	choices JSON NOT NULL, 
	answer_idx INTEGER NOT NULL, 
	explanation TEXT NOT NULL, 
	updated_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(lesson_id) REFERENCES lesson (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE INDEX ix_quiz_lesson_id ON quiz (lesson_id);
CREATE INDEX ix_quiz_updated_at ON quiz (updated_at);

CREATE TABLE vt_fill (
	order_id BIGINT NOT NULL, 
	user_id BIGINT NOT NULL, 
	code VARCHAR(6) NOT NULL, 
	side VARCHAR(4) NOT NULL, 
	qty INTEGER NOT NULL, 
	price DOUBLE NOT NULL, 
	fee DOUBLE NOT NULL, 
	trade_date DATE NOT NULL, 
	filled_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (order_id), 
	FOREIGN KEY(order_id) REFERENCES vt_order (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE INDEX ix_vt_fill_user_id ON vt_fill (user_id);

CREATE TABLE quiz_attempt (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT NOT NULL, 
	quiz_id BIGINT NOT NULL, 
	choice_idx INTEGER NOT NULL, 
	is_correct BOOL NOT NULL, 
	at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE CASCADE, 
	FOREIGN KEY(quiz_id) REFERENCES quiz (id) ON DELETE CASCADE
) ENGINE=InnoDB;

CREATE INDEX ix_quiz_attempt_user_id ON quiz_attempt (user_id);


-- 과거 시뮬레이션 조회 기록 (2026-11-30 추가, 관리자 통계용. 결과 숫자는 저장하지 않음)
CREATE TABLE sim_log (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	user_id BIGINT, 
	code VARCHAR(6) NOT NULL, 
	base_date DATE NOT NULL, 
	trade_date DATE, 
	weeks INTEGER NOT NULL, 
	stage VARCHAR(10) NOT NULL, 
	status VARCHAR(10) NOT NULL, 
	created_at DATETIME(6) NOT NULL, 
	PRIMARY KEY (id), 
	FOREIGN KEY(user_id) REFERENCES app_user (id) ON DELETE SET NULL
) ENGINE=InnoDB;

CREATE INDEX ix_sim_log_user_id ON sim_log (user_id);
CREATE INDEX ix_sim_log_code ON sim_log (code, created_at);
CREATE INDEX ix_sim_log_created_at ON sim_log (created_at);
