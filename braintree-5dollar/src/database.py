import os
import psycopg2
from psycopg2 import pool
from psycopg2.extras import RealDictCursor
from datetime import datetime, timedelta
import time

DATABASE_URL = os.getenv('DATABASE_URL')

CARDS_LOG_DIR = '/tmp/checked_cards'

# Connection pool for better connection management
connection_pool = None

def init_connection_pool():
    """Initialize PostgreSQL connection pool with keepalive settings"""
    global connection_pool
    try:
        if connection_pool is None:
            connection_pool = psycopg2.pool.ThreadedConnectionPool(
                minconn=1,
                maxconn=20,
                dsn=DATABASE_URL,
                keepalives=1,
                keepalives_idle=30,
                keepalives_interval=10,
                keepalives_count=5
            )
            print("✅ Database connection pool initialized with keepalive settings")
    except Exception as e:
        print(f"❌ Error initializing connection pool: {e}")

def ensure_log_directory():
    """Create log directory if it doesn't exist"""
    if not os.path.exists(CARDS_LOG_DIR):
        os.makedirs(CARDS_LOG_DIR)

def save_card_to_file(card_number, exp_month, exp_year, cvv, status, message):
    """
    Save checked card to appropriate file based on result status
    Categories:
    - live.txt: CVV/CCN errors (card is live but has validation issues)
    - approved.txt: Successfully approved cards
    - declined.txt: Declined/Failed cards
    - errors.txt: Unknown responses and other errors
    """
    try:
        ensure_log_directory()
        
        card_line = f"{card_number}|{exp_month}|{exp_year}|{cvv}\n"
        
        filename = None
        if status == "Success":
            filename = "approved.txt"
        elif status == "Live":
            filename = "live.txt"
        elif status in ["Declined", "Failure"]:
            filename = "declined.txt"
        else:
            filename = "errors.txt"
        
        filepath = os.path.join(CARDS_LOG_DIR, filename)
        
        with open(filepath, 'a', encoding='utf-8') as f:
            f.write(card_line)
        
        print(f"📝 Card saved to {filename}")
        
    except Exception as e:
        print(f"⚠️  Error saving card to file: {e}")

def get_connection(retry_count=3):
    """
    Get database connection from pool with enhanced retry logic and validation
    
    Args:
        retry_count: Number of retries on connection failure
    
    Returns:
        Database connection from pool
    """
    global connection_pool
    
    # Initialize pool if not exists
    if connection_pool is None:
        init_connection_pool()
    
    # Try to get connection with retries
    for attempt in range(retry_count):
        try:
            conn = connection_pool.getconn()
            
            # Enhanced validation - test connection is alive with transaction
            try:
                conn.isolation_level  # Check if connection object is valid
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                result = cursor.fetchone()
                cursor.close()
                
                # Additional check: ensure connection isn't in a failed transaction state
                if conn.closed:
                    raise Exception("Connection is closed")
                
                return conn
                
            except Exception as validation_error:
                # Connection is dead or in bad state, close it and try again
                print(f"⚠️ Invalid connection detected: {validation_error}, reconnecting... (attempt {attempt + 1}/{retry_count})")
                try:
                    connection_pool.putconn(conn, close=True)
                except Exception as close_error:
                    print(f"⚠️ Error closing dead connection: {close_error}")
                
                if attempt < retry_count - 1:
                    time.sleep(0.5)
                    continue
                else:
                    raise validation_error
        
        except Exception as e:
            print(f"❌ Connection error (attempt {attempt + 1}/{retry_count}): {e}")
            
            if attempt < retry_count - 1:
                # Reinitialize pool on persistent errors
                print("🔄 Reinitializing connection pool...")
                connection_pool = None
                init_connection_pool()
                time.sleep(1)
            else:
                # Fallback to direct connection if pool fails
                print("⚠️ Connection pool failed, using direct connection with keepalive")
                return psycopg2.connect(
                    DATABASE_URL,
                    keepalives=1,
                    keepalives_idle=30,
                    keepalives_interval=10,
                    keepalives_count=5
                )
    
    # Final fallback
    print("⚠️ Using final fallback direct connection")
    return psycopg2.connect(
        DATABASE_URL,
        keepalives=1,
        keepalives_idle=30,
        keepalives_interval=10,
        keepalives_count=5
    )

def release_connection(conn):
    """
    Return connection to pool
    
    Args:
        conn: Database connection to release
    """
    global connection_pool
    
    if connection_pool is not None:
        try:
            connection_pool.putconn(conn)
        except Exception as e:
            print(f"⚠️ Error releasing connection: {e}")
    else:
        # If no pool, just close the connection
        try:
            conn.close()
        except:
            pass

def init_database():
    # Initialize connection pool first
    init_connection_pool()
    
    conn = get_connection()
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS card_checks (
            id SERIAL PRIMARY KEY,
            card_last4 VARCHAR(4) NOT NULL,
            card_bin VARCHAR(6) NOT NULL,
            exp_month VARCHAR(2) NOT NULL,
            exp_year VARCHAR(4) NOT NULL,
            status VARCHAR(50) NOT NULL,
            message TEXT,
            country VARCHAR(100),
            card_brand VARCHAR(50),
            card_type VARCHAR(50),
            card_category VARCHAR(50),
            bank VARCHAR(200),
            checked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            user_id VARCHAR(100),
            gateway VARCHAR(50) DEFAULT 'braintree'
        )
    """)
    
    # Add gateway column if it doesn't exist
    cursor.execute("""
        ALTER TABLE card_checks ADD COLUMN IF NOT EXISTS gateway VARCHAR(50) DEFAULT 'braintree'
    """)

    # Ensure exp_year column can store 4-digit years (some code stores full year like '2025')
    try:
        cursor.execute("""
            ALTER TABLE card_checks ALTER COLUMN exp_year TYPE VARCHAR(4)
        """)
    except Exception:
        # If alteration fails for any reason, ignore and continue (table may be newly created)
        pass
    
    # Add session_id column if it doesn't exist
    cursor.execute("""
        ALTER TABLE card_checks ADD COLUMN IF NOT EXISTS session_id INTEGER
    """)
    
    # Add card_full column if it doesn't exist
    cursor.execute("""
        ALTER TABLE card_checks ADD COLUMN IF NOT EXISTS card_full VARCHAR(20)
    """)
    
    # Add cvv column if it doesn't exist
    cursor.execute("""
        ALTER TABLE card_checks ADD COLUMN IF NOT EXISTS cvv VARCHAR(4)
    """)
    
    # Then create indexes
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_checked_at ON card_checks(checked_at)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_status ON card_checks(status)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_card_bin ON card_checks(card_bin)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_gateway ON card_checks(gateway)
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS authorized_users (
            user_id BIGINT PRIMARY KEY,
            username VARCHAR(100),
            first_name VARCHAR(100),
            added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            added_by BIGINT,
            is_admin BOOLEAN DEFAULT FALSE,
            credits INTEGER DEFAULT 0
        )
    """)
    
    cursor.execute("""
        ALTER TABLE authorized_users ADD COLUMN IF NOT EXISTS credits INTEGER DEFAULT 0
    """)
    
    cursor.execute("""
        ALTER TABLE authorized_users ADD COLUMN IF NOT EXISTS last_check_time TIMESTAMP
    """)
    
    # Create payments table for Telegram Stars
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS star_payments (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL,
            payment_id VARCHAR(255) UNIQUE,
            amount_stars INTEGER NOT NULL,
            credits_received INTEGER NOT NULL,
            invoice_payload VARCHAR(255),
            status VARCHAR(20) DEFAULT 'paid',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES authorized_users(user_id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS user_subscriptions (
            user_id BIGINT PRIMARY KEY,
            plan VARCHAR(20) DEFAULT 'free',
            daily_limit INTEGER DEFAULT 10,
            checks_today INTEGER DEFAULT 0,
            last_reset_date DATE DEFAULT CURRENT_DATE,
            upgraded_at TIMESTAMP,
            upgraded_by BIGINT,
            FOREIGN KEY (user_id) REFERENCES authorized_users(user_id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS redeem_codes (
            id SERIAL PRIMARY KEY,
            code VARCHAR(20) UNIQUE NOT NULL,
            credits INTEGER NOT NULL,
            created_by BIGINT NOT NULL,
            used_by BIGINT,
            used_at TIMESTAMP,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (created_by) REFERENCES authorized_users(user_id) ON DELETE CASCADE,
            FOREIGN KEY (used_by) REFERENCES authorized_users(user_id) ON DELETE SET NULL
        )
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_code ON redeem_codes(code)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_used_by ON redeem_codes(used_by)
    """)
    
    # Create auto_scrape_sessions table
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS auto_scrape_sessions (
            id SERIAL PRIMARY KEY,
            user_id BIGINT NOT NULL,
            channel VARCHAR(100) NOT NULL,
            target_bin VARCHAR(10),
            is_active BOOLEAN DEFAULT TRUE,
            cards_checked INTEGER DEFAULT 0,
            last_message_id BIGINT DEFAULT 0,
            started_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            stopped_at TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES authorized_users(user_id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_auto_scrape_user ON auto_scrape_sessions(user_id)
    """)
    cursor.execute("""
        CREATE INDEX IF NOT EXISTS idx_auto_scrape_active ON auto_scrape_sessions(is_active)
    """)
    
    conn.commit()
    cursor.close()
    conn.close()
    print("✅ Database initialized successfully!")

def save_check_result(card_number, exp_month, exp_year, status, message, 
                      country='', brand='', card_type='', category='', bank='', user_id='', cvv='', gateway='braintree', session_id=None):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        card_last4 = card_number[-4:] if len(card_number) >= 4 else card_number
        card_bin = card_number[:6] if len(card_number) >= 6 else card_number
        
        cursor.execute("""
            INSERT INTO card_checks 
            (card_last4, card_bin, card_full, exp_month, exp_year, cvv, status, message, 
             country, card_brand, card_type, card_category, bank, user_id, gateway, session_id)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
        """, (card_last4, card_bin, card_number, exp_month, exp_year, cvv, status, message,
              country, brand, card_type, category, bank, user_id, gateway, session_id))
        
        result_id = cursor.fetchone()[0]
        conn.commit()
        cursor.close()
        conn.close()
        
        if cvv:
            save_card_to_file(card_number, exp_month, exp_year, cvv, status, message)
        
        return result_id
    except Exception as e:
        print(f"❌ Error saving to database: {e}")
        return None

def get_today_stats():
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        today = datetime.now().date()
        
        cursor.execute("""
            SELECT 
                COUNT(*) as total,
                COUNT(CASE WHEN status = 'Approved' THEN 1 END) as approved,
                COUNT(CASE WHEN status = 'LIVE' THEN 1 END) as live,
                COUNT(CASE WHEN status = 'Declined' THEN 1 END) as declined,
                COUNT(CASE WHEN status = 'CVV ERROR' THEN 1 END) as cvv_error,
                COUNT(CASE WHEN status NOT IN ('Approved', 'LIVE', 'Declined', 'CVV ERROR') THEN 1 END) as other
            FROM card_checks
            WHERE DATE(checked_at) = %s
        """, (today,))
        
        stats = cursor.fetchone()
        cursor.close()
        conn.close()
        return stats
    except Exception as e:
        print(f"❌ Error getting stats: {e}")
        return None

def get_recent_checks(limit=10):
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT card_last4, card_brand, status, country, checked_at
            FROM card_checks
            ORDER BY checked_at DESC
            LIMIT %s
        """, (limit,))
        
        results = cursor.fetchall()
        cursor.close()
        conn.close()
        return results
    except Exception as e:
        print(f"❌ Error getting recent checks: {e}")
        return []

def check_duplicate(card_number, days=7):
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        card_last4 = card_number[-4:] if len(card_number) >= 4 else card_number
        card_bin = card_number[:6] if len(card_number) >= 6 else card_number
        cutoff_date = datetime.now() - timedelta(days=days)
        
        cursor.execute("""
            SELECT status, message, checked_at
            FROM card_checks
            WHERE card_last4 = %s AND card_bin = %s AND checked_at > %s
            ORDER BY checked_at DESC
            LIMIT 1
        """, (card_last4, card_bin, cutoff_date))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        print(f"❌ Error checking duplicate: {e}")
        return None

def is_user_authorized(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT user_id FROM authorized_users WHERE user_id = %s
        """, (user_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result is not None
    except Exception as e:
        print(f"❌ Error checking authorization: {e}")
        return False

def is_admin(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT is_admin FROM authorized_users WHERE user_id = %s
        """, (user_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result and result[0]
    except Exception as e:
        print(f"❌ Error checking admin status: {e}")
        return False

def add_authorized_user(user_id, username, first_name, added_by, is_admin=False):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        # Only set credits to 100 on first insert, preserve existing credits on update
        cursor.execute("""
            INSERT INTO authorized_users (user_id, username, first_name, added_by, is_admin, credits)
            VALUES (%s, %s, %s, %s, %s, 100)
            ON CONFLICT (user_id) DO UPDATE 
            SET username = EXCLUDED.username, 
                first_name = EXCLUDED.first_name,
                is_admin = EXCLUDED.is_admin
            RETURNING user_id
        """, (user_id, username, first_name, added_by, is_admin))
        
        result = cursor.fetchone()
        
        if result:
            cursor.execute("""
                INSERT INTO user_subscriptions (user_id, plan, daily_limit, checks_today)
                VALUES (%s, 'free', 10, 0)
                ON CONFLICT (user_id) DO NOTHING
            """, (user_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        return result is not None
    except Exception as e:
        print(f"❌ Error adding authorized user: {e}")
        return False

def remove_authorized_user(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            DELETE FROM authorized_users WHERE user_id = %s
        """, (user_id,))
        
        rows_deleted = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        return rows_deleted > 0
    except Exception as e:
        print(f"❌ Error removing authorized user: {e}")
        return False

def get_authorized_users():
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT user_id, username, first_name, added_at, is_admin, credits
            FROM authorized_users
            ORDER BY added_at DESC
        """)
        
        results = cursor.fetchall()
        cursor.close()
        conn.close()
        return results
    except Exception as e:
        print(f"❌ Error getting authorized users: {e}")
        return []

def get_user_credits(user_id):
    """Get user's current credits balance"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT credits FROM authorized_users WHERE user_id = %s
        """, (user_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if result:
            return result[0]
        return 0
    except Exception as e:
        print(f"❌ Error getting user credits: {e}")
        return 0

def add_credits(user_id, amount):
    """Add credits to user's balance"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE authorized_users 
            SET credits = credits + %s 
            WHERE user_id = %s
            RETURNING credits
        """, (amount, user_id))
        
        result = cursor.fetchone()
        conn.commit()
        cursor.close()
        conn.close()
        
        if result:
            return result[0]
        return None
    except Exception as e:
        print(f"❌ Error adding credits: {e}")
        return None

def deduct_credits(user_id, amount=1):
    """Deduct credits from user's balance (default 1 credit per card check)"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE authorized_users 
            SET credits = GREATEST(credits - %s, 0)
            WHERE user_id = %s
            RETURNING credits
        """, (amount, user_id))
        
        result = cursor.fetchone()
        conn.commit()
        cursor.close()
        conn.close()
        
        if result is not None:
            return result[0]
        return None
    except Exception as e:
        print(f"❌ Error deducting credits: {e}")
        return None

def has_enough_credits(user_id, amount=1):
    """Check if user has enough credits for a card check"""
    try:
        credits = get_user_credits(user_id)
        return credits >= amount
    except Exception as e:
        print(f"❌ Error checking credits: {e}")
        return False

def init_admin_user(admin_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        # Give admin 999999 credits on first insert, preserve existing credits on update
        cursor.execute("""
            INSERT INTO authorized_users (user_id, username, first_name, added_by, is_admin, credits)
            VALUES (%s, 'admin', 'Admin', %s, TRUE, 999999)
            ON CONFLICT (user_id) DO UPDATE SET is_admin = TRUE
        """, (admin_id, admin_id))
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Error initializing admin: {e}")
        return False

def init_user_subscription(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO user_subscriptions (user_id, plan, daily_limit, checks_today)
            VALUES (%s, 'free', 10, 0)
            ON CONFLICT (user_id) DO NOTHING
        """, (user_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Error initializing subscription: {e}")
        return False

def get_user_subscription(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT * FROM user_subscriptions WHERE user_id = %s
        """, (user_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        return result
    except Exception as e:
        print(f"❌ Error getting subscription: {e}")
        return None

def check_and_reset_daily_limit(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT * FROM user_subscriptions WHERE user_id = %s
        """, (user_id,))
        
        sub = cursor.fetchone()
        
        if not sub:
            cursor.close()
            conn.close()
            return None
        
        today = datetime.now().date()
        
        if sub['last_reset_date'] != today:
            cursor.execute("""
                UPDATE user_subscriptions
                SET checks_today = 0, last_reset_date = %s
                WHERE user_id = %s
            """, (today, user_id))
            conn.commit()
            sub['checks_today'] = 0
            sub['last_reset_date'] = today
        
        cursor.close()
        conn.close()
        return sub
    except Exception as e:
        print(f"❌ Error checking daily limit: {e}")
        return None

def can_user_check(user_id):
    try:
        sub = check_and_reset_daily_limit(user_id)
        
        if not sub:
            return False, "No subscription found", 0, 0
        
        if sub['plan'] == 'premium':
            return True, "premium", -1, -1
        
        if sub['checks_today'] >= sub['daily_limit']:
            return False, "limit_reached", sub['checks_today'], sub['daily_limit']
        
        return True, "ok", sub['checks_today'], sub['daily_limit']
    except Exception as e:
        print(f"❌ Error checking if user can check: {e}")
        return False, "error", 0, 0

def increment_user_checks(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE user_subscriptions
            SET checks_today = checks_today + 1
            WHERE user_id = %s
        """, (user_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Error incrementing checks: {e}")
        return False

def upgrade_user_to_premium(user_id, upgraded_by):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE user_subscriptions
            SET plan = 'premium', upgraded_at = CURRENT_TIMESTAMP, upgraded_by = %s
            WHERE user_id = %s
        """, (upgraded_by, user_id))
        
        rows_updated = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        return rows_updated > 0
    except Exception as e:
        print(f"❌ Error upgrading to premium: {e}")
        return False

def downgrade_user_to_free(user_id):
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE user_subscriptions
            SET plan = 'free', daily_limit = 10, upgraded_at = NULL, upgraded_by = NULL
            WHERE user_id = %s
        """, (user_id,))
        
        rows_updated = cursor.rowcount
        conn.commit()
        cursor.close()
        conn.close()
        return rows_updated > 0
    except Exception as e:
        print(f"❌ Error downgrading to free: {e}")
        return False

def get_all_subscriptions():
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT s.*, u.username, u.first_name
            FROM user_subscriptions s
            JOIN authorized_users u ON s.user_id = u.user_id
            ORDER BY s.plan DESC, s.checks_today DESC
        """)
        
        results = cursor.fetchall()
        cursor.close()
        conn.close()
        return results
    except Exception as e:
        print(f"❌ Error getting subscriptions: {e}")
        return []

def check_cooldown(user_id, cooldown_seconds=60):
    """
    Check if user needs to wait before next check
    Returns: (can_check: bool, remaining_seconds: int)
    """
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT last_check_time FROM authorized_users WHERE user_id = %s
        """, (user_id,))
        
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if not result or not result['last_check_time']:
            return True, 0
        
        last_check = result['last_check_time']
        now = datetime.now()
        
        # Calculate time difference
        time_diff = (now - last_check).total_seconds()
        
        if time_diff >= cooldown_seconds:
            return True, 0
        else:
            remaining = int(cooldown_seconds - time_diff)
            return False, remaining
            
    except Exception as e:
        print(f"❌ Error checking cooldown: {e}")
        return True, 0

def update_last_check_time(user_id):
    """Update user's last check time to now"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE authorized_users 
            SET last_check_time = CURRENT_TIMESTAMP 
            WHERE user_id = %s
        """, (user_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        return True
    except Exception as e:
        print(f"❌ Error updating last check time: {e}")
        return False

def create_redeem_code(code, credits, created_by):
    """Create a new redeem code"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO redeem_codes (code, credits, created_by)
            VALUES (%s, %s, %s)
            RETURNING id
        """, (code, credits, created_by))
        code_id = cursor.fetchone()[0]
        conn.commit()
        cursor.close()
        conn.close()
        print(f"✅ Created redeem code: {code}")
        return True
    except Exception as e:
        print(f"Error creating redeem code: {e}")
        return False

def check_code_validity(code):
    """Check if a redeem code is valid and unused"""
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT code, credits, used_by, used_at
            FROM redeem_codes
            WHERE code = %s
        """, (code,))
        result = cursor.fetchone()
        cursor.close()
        conn.close()
        
        if not result:
            return {'valid': False, 'reason': 'Code not found'}
        
        if result['used_by'] is not None:
            return {'valid': False, 'reason': 'Code already used'}
        
        return {'valid': True, 'credits': result['credits']}
    except Exception as e:
        print(f"Error checking code validity: {e}")
        return {'valid': False, 'reason': 'Database error'}

def use_redeem_code(code, user_id):
    """Redeem a code and add credits to user"""
    try:
        validity = check_code_validity(code)
        
        if not validity['valid']:
            return {'success': False, 'message': validity['reason']}
        
        credits_to_add = validity['credits']
        
        conn = get_connection()
        cursor = conn.cursor()
        
        # Mark code as used
        cursor.execute("""
            UPDATE redeem_codes
            SET used_by = %s, used_at = CURRENT_TIMESTAMP
            WHERE code = %s
        """, (user_id, code))
        
        # Add credits to user
        cursor.execute("""
            UPDATE authorized_users
            SET credits = credits + %s
            WHERE user_id = %s
            RETURNING credits
        """, (credits_to_add, user_id))
        
        new_balance = cursor.fetchone()[0]
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print(f"✅ User {user_id} redeemed code {code} for {credits_to_add} credits")
        return {
            'success': True,
            'credits_added': credits_to_add,
            'new_balance': new_balance
        }
    except Exception as e:
        print(f"Error using redeem code: {e}")
        return {'success': False, 'message': 'Database error'}

def get_all_redeem_codes():
    """Get all redeem codes (admin only)"""
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        cursor.execute("""
            SELECT 
                rc.code,
                rc.credits,
                rc.created_at,
                rc.used_by,
                rc.used_at,
                u.username as used_by_username
            FROM redeem_codes rc
            LEFT JOIN authorized_users u ON rc.used_by = u.user_id
            ORDER BY rc.created_at DESC
        """)
        codes = cursor.fetchall()
        cursor.close()
        conn.close()
        return codes
    except Exception as e:
        print(f"Error getting redeem codes: {e}")
        return []

def save_star_payment(user_id, payment_id, amount_stars, credits_received, invoice_payload):
    """Save a Telegram Stars payment to database"""
    conn = get_connection()
    cursor = conn.cursor()
    
    try:
        cursor.execute("""
            INSERT INTO star_payments (user_id, payment_id, amount_stars, credits_received, invoice_payload)
            VALUES (%s, %s, %s, %s, %s)
        """, (user_id, payment_id, amount_stars, credits_received, invoice_payload))
        conn.commit()
        print(f"✅ Star payment saved: {amount_stars} stars → {credits_received} credits for user {user_id}")
        return True
    except Exception as e:
        conn.rollback()
        print(f"❌ Error saving star payment: {e}")
        return False
    finally:
        cursor.close()
        conn.close()

def get_user_payments(user_id):
    """Get all payments for a user"""
    conn = get_connection()
    cursor = conn.cursor(cursor_factory=RealDictCursor)
    
    try:
        cursor.execute("""
            SELECT * FROM star_payments 
            WHERE user_id = %s 
            ORDER BY created_at DESC
        """, (user_id,))
        return cursor.fetchall()
    except Exception as e:
        print(f"❌ Error getting user payments: {e}")
        return []
    finally:
        cursor.close()
        conn.close()

def create_auto_scrape_session(user_id, channel, target_bin=None):
    """Create a new auto-scrape session"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO auto_scrape_sessions (user_id, channel, target_bin, is_active)
            VALUES (%s, %s, %s, TRUE)
            RETURNING id
        """, (user_id, channel, target_bin))
        
        session_id = cursor.fetchone()[0]
        conn.commit()
        cursor.close()
        conn.close()
        
        print(f"✅ Auto-scrape session created: ID={session_id}, User={user_id}, Channel={channel}")
        return session_id
    except Exception as e:
        print(f"❌ Error creating auto-scrape session: {e}")
        return None

def stop_auto_scrape_session(session_id):
    """Stop an active auto-scrape session"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE auto_scrape_sessions 
            SET is_active = FALSE, stopped_at = CURRENT_TIMESTAMP
            WHERE id = %s
        """, (session_id,))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        print(f"✅ Auto-scrape session {session_id} stopped")
        return True
    except Exception as e:
        print(f"❌ Error stopping auto-scrape session: {e}")
        return False

def get_active_auto_scrape_sessions():
    """Get all active auto-scrape sessions"""
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT * FROM auto_scrape_sessions 
            WHERE is_active = TRUE
            ORDER BY started_at DESC
        """)
        
        sessions = cursor.fetchall()
        cursor.close()
        conn.close()
        
        return sessions
    except Exception as e:
        print(f"❌ Error getting active sessions: {e}")
        return []

def get_user_auto_scrape_sessions(user_id):
    """Get all auto-scrape sessions for a user"""
    try:
        conn = get_connection()
        cursor = conn.cursor(cursor_factory=RealDictCursor)
        
        cursor.execute("""
            SELECT * FROM auto_scrape_sessions 
            WHERE user_id = %s
            ORDER BY started_at DESC
        """, (user_id,))
        
        sessions = cursor.fetchall()
        cursor.close()
        conn.close()
        
        return sessions
    except Exception as e:
        print(f"❌ Error getting user sessions: {e}")
        return []

def update_auto_scrape_progress(session_id, cards_checked, last_message_id):
    """Update progress for an auto-scrape session"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE auto_scrape_sessions 
            SET cards_checked = cards_checked + %s,
                last_message_id = %s
            WHERE id = %s
        """, (cards_checked, last_message_id, session_id))
        
        conn.commit()
        cursor.close()
        conn.close()
        
        return True
    except Exception as e:
        print(f"❌ Error updating auto-scrape progress: {e}")
        return False

def stop_user_auto_scrape_sessions(user_id):
    """Stop all active auto-scrape sessions for a user"""
    try:
        conn = get_connection()
        cursor = conn.cursor()
        
        cursor.execute("""
            UPDATE auto_scrape_sessions 
            SET is_active = FALSE, stopped_at = CURRENT_TIMESTAMP
            WHERE user_id = %s AND is_active = TRUE
            RETURNING id
        """, (user_id,))
        
        stopped_ids = [row[0] for row in cursor.fetchall()]
        conn.commit()
        cursor.close()
        conn.close()
        
        print(f"✅ Stopped {len(stopped_ids)} sessions for user {user_id}")
        return stopped_ids
    except Exception as e:
        print(f"❌ Error stopping user sessions: {e}")
        return []

if __name__ == '__main__':
    init_database()
