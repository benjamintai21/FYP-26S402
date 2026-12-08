import { useEffect, useState } from 'react';
import { getChallenges, getCohorts, getLeaderboard, joinChallenge, leaveChallenge, joinCohort, leaveCohort } from '../api';
import Icon from './Icon';

const MEDALS = ['🥇', '🥈', '🥉'];
const PODIUM_STYLES = [
  { bg: '#fefce8', border: '#facc15', text: '#854d0e' },
  { bg: '#f8fafc', border: '#cbd5e1', text: '#334155' },
  { bg: '#fff7ed', border: '#fdba74', text: '#9a3412' },
];
const METRIC_META = {
  steps: { label: 'Steps Challenge', unit: 'steps' },
  workouts: { label: 'Workouts Challenge', unit: 'sessions' },
  active_minutes: { label: 'Active Minutes', unit: 'mins' },
  sleep_consistency: { label: 'Sleep Consistency', unit: 'nights' },
};

export default function Community({ member }) {
  const [challenges, setChallenges] = useState([]);
  const [cohorts, setCohorts] = useState([]);
  const [leaderboard, setLeaderboard] = useState(null);
  const [selectedChallengeId, setSelectedChallengeId] = useState(null);
  const [joinedChallenges, setJoinedChallenges] = useState({});
  const [joinedCohorts, setJoinedCohorts] = useState({});
  const [joinModalChallenge, setJoinModalChallenge] = useState(null);
  const [modalConsent, setModalConsent] = useState(false);
  const [joinModalCohort, setJoinModalCohort] = useState(null);
  const [cohortModalConsent, setCohortModalConsent] = useState(false);
  const [busyId, setBusyId] = useState(null);
  const [loadingBoard, setLoadingBoard] = useState(false);
  const [message, setMessage] = useState('');
  const [error, setError] = useState('');

  const loadLeaderboard = async (id) => {
    setError('');
    setSelectedChallengeId(id);
    setLoadingBoard(true);
    try {
      const data = await getLeaderboard(id);
      setLeaderboard(data);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoadingBoard(false);
    }
  };

  useEffect(() => {
    let active = true;
    Promise.all([getChallenges(), getCohorts()])
      .then(([a, b]) => {
        if (!active) return;
        const list = a.challenges || [];
        const cohortList = b.cohorts || [];
        setChallenges(list);
        setCohorts(cohortList);
        setJoinedChallenges(Object.fromEntries(list.map((c) => [c.id, Boolean(c.joined)])));
        setJoinedCohorts(Object.fromEntries(cohortList.map((c) => [c.id, Boolean(c.joined)])));
        if (list.length > 0) {
          setSelectedChallengeId(list[0].id);
          getLeaderboard(list[0].id)
            .then((lb) => { if (active) setLeaderboard(lb); })
            .catch(() => {});
        }
      })
      .catch((err) => { if (active) setError(err.message); });
    return () => { active = false; };
  }, []);

  const handleJoinChallenge = async (challenge) => {
    setError('');
    setMessage('');
    setBusyId(`ch-${challenge.id}`);
    try {
      await joinChallenge(challenge.id);
      setJoinedChallenges((prev) => ({ ...prev, [challenge.id]: true }));
      setMessage(`Joined "${challenge.title}"! Your non-simulated steps are now tracked on the leaderboard.`);
      await loadLeaderboard(challenge.id);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  const handleLeaveChallenge = async (challenge) => {
    setError('');
    setMessage('');
    setBusyId(`ch-${challenge.id}`);
    try {
      await leaveChallenge(challenge.id);
      setJoinedChallenges((prev) => ({ ...prev, [challenge.id]: false }));
      setMessage(`Left "${challenge.title}" and withdrew leaderboard sharing.`);
      if (selectedChallengeId === challenge.id) {
        await loadLeaderboard(challenge.id);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  const handleCohortAction = async (cohort, action) => {
    setError('');
    setMessage('');
    setBusyId(`co-${cohort.id}`);
    try {
      if (action === 'join') {
        await joinCohort(cohort.id);
        setJoinedCohorts((prev) => ({ ...prev, [cohort.id]: true }));
        setMessage(`Opted into "${cohort.name}".`);
      } else {
        await leaveCohort(cohort.id);
        setJoinedCohorts((prev) => ({ ...prev, [cohort.id]: false }));
        setMessage(`Withdrew from "${cohort.name}".`);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyId(null);
    }
  };

  const targetSteps = leaderboard?.challenge?.target || 50000;
  const boardUnit = METRIC_META[leaderboard?.challenge?.metric]?.unit || 'steps';
  const standingsList = leaderboard?.standings || [];
  const topThree = standingsList.slice(0, 3);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
      {error && <div className="alert-error" role="alert">{error}</div>}
      {message && (
        <div style={{ background: '#fff7ed', border: '1px solid #f97316', color: '#9a3412', padding: '0.75rem 1rem', borderRadius: '8px', fontWeight: 500 }}>
          ✓ {message}
        </div>
      )}

      {/* STEP CHALLENGES SECTION */}
      <section className="card" style={{ padding: '1.5rem' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
          <div>
            <div style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem', background: '#fef3c7', color: '#92400e', padding: '0.2rem 0.65rem', borderRadius: '999px', fontSize: '0.75rem', fontWeight: 700, marginBottom: '0.4rem' }}>
              <Icon name="trophy" size={14} /> LIVE CHALLENGES
            </div>
            <h2 style={{ margin: 0, fontSize: '1.35rem' }}>Community Challenges &amp; Standings</h2>
            <p className="sub-text" style={{ margin: '0.25rem 0 0 0', fontSize: '0.88rem' }}>
              Compete using your non-simulated activity logs under a privacy-safe pseudonym. Withdraw anytime by clicking Leave.
            </p>
          </div>
        </div>

        {challenges.length === 0 ? (
          <p className="sub-text">No active challenges available right now.</p>
        ) : (
          <div className="responsive-card-grid" style={{ marginBottom: '1.5rem' }}>
            {challenges.map((challenge) => {
              const isSelected = selectedChallengeId === challenge.id;
              const isJoined = Boolean(joinedChallenges[challenge.id]);
              return (
                <div
                  key={challenge.id}
                  className="card"
                  style={{
                    border: isSelected ? '2px solid #f97316' : '1px solid #e2e8f0',
                    background: isSelected ? '#ffffff' : '#ffffff',
                    display: 'flex',
                    flexDirection: 'column',
                    justifyContent: 'space-between',
                    padding: '1.25rem',
                  }}
                >
                  <div>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem', gap: '0.5rem', flexWrap: 'wrap' }}>
                      <span style={{ background: '#f1f5f9', color: '#475569', fontSize: '0.75rem', fontWeight: 600, padding: '0.2rem 0.55rem', borderRadius: '6px' }}>
                        {METRIC_META[challenge.metric]?.label || 'Steps Challenge'} · {challenge.business}
                      </span>
                      {isJoined && (
                        <span style={{ background: '#fff7ed', color: '#9a3412', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                          ✓ JOINED
                        </span>
                      )}
                    </div>
                    <h3 style={{ margin: '0 0 0.4rem 0', fontSize: '1.15rem' }}>{challenge.title}</h3>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.25rem', fontSize: '0.85rem', color: '#475569', marginBottom: '1rem' }}>
                      <div>📅 <strong>Duration:</strong> {challenge.startDate} to {challenge.endDate}</div>
                      <div>🎯 <strong>Target Goal:</strong> {Number(challenge.target).toLocaleString()} {METRIC_META[challenge.metric]?.unit || 'steps'}</div>
                      <div style={{ color: '#ea580c', fontWeight: 600 }}>🏆 <strong>Rewards:</strong> +50 pts to join · +150 pts on completion</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', paddingTop: '0.75rem', borderTop: '1px solid #f1f5f9' }}>
                    <button
                      type="button"
                      className={isSelected ? 'submit-btn' : 'btn-outline'}
                      style={{ flex: 1, padding: '0.45rem 0.75rem', fontSize: '0.85rem', width: 'auto' }}
                      onClick={() => loadLeaderboard(challenge.id)}
                    >
                      {isSelected ? 'Viewing Standings' : 'View Leaderboard'}
                    </button>
                    {member && (
                      isJoined ? (
                        <button
                          type="button"
                          className="btn-outline"
                          style={{ padding: '0.45rem 0.75rem', fontSize: '0.85rem', color: '#dc2626', borderColor: '#fca5a5' }}
                          disabled={busyId === `ch-${challenge.id}`}
                          onClick={() => handleLeaveChallenge(challenge)}
                        >
                          Leave
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn-outline"
                          style={{ padding: '0.45rem 0.75rem', fontSize: '0.85rem', borderColor: '#f97316', color: '#ea580c' }}
                          disabled={busyId === `ch-${challenge.id}`}
                          onClick={() => {
                            setModalConsent(false);
                            setJoinModalChallenge(challenge);
                          }}
                        >
                          {busyId === `ch-${challenge.id}` ? 'Joining...' : 'Join (+50 pts)'}
                        </button>
                      )
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* LIVE LEADERBOARD PANEL */}
        {leaderboard && (
          <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '14px', padding: '1.35rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '1rem' }}>
              <div>
                <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#0f172a' }}>
                  🏆 {leaderboard.challenge.title} — Live Leaderboard
                </h3>
                <p className="sub-text" style={{ margin: '0.2rem 0 0 0', fontSize: '0.82rem' }}>{leaderboard.note}</p>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                {leaderboard.currentUserRank && (
                  <span style={{ background: '#fff7ed', border: '1px solid #f97316', color: '#9a3412', fontSize: '0.8rem', fontWeight: 700, padding: '0.25rem 0.65rem', borderRadius: '999px' }}>
                    Your Position: #{leaderboard.currentUserRank}
                  </span>
                )}
                <button
                  type="button"
                  className="btn-outline btn-sm"
                  onClick={() => loadLeaderboard(leaderboard.challenge.id)}
                  disabled={loadingBoard}
                >
                  {loadingBoard ? 'Refreshing...' : '↻ Refresh'}
                </button>
              </div>
            </div>

            {standingsList.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '2rem 1rem', background: '#ffffff', borderRadius: '10px', border: '1px dashed #cbd5e1' }}>
                <p style={{ margin: 0, fontWeight: 600, color: '#475569' }}>No participants on the leaderboard yet.</p>
                <p className="sub-text" style={{ margin: '0.25rem 0 0 0', fontSize: '0.85rem' }}>
                  Check the consent box above and click <strong>Join</strong> to claim the #1 spot!
                </p>
              </div>
            ) : (
              <>
                {/* Top 3 Podium */}
                {topThree.length > 0 && (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(170px, 1fr))', gap: '0.85rem', marginBottom: '1.25rem' }}>
                    {topThree.map((entry, idx) => {
                      const st = PODIUM_STYLES[idx] || PODIUM_STYLES[2];
                      const pct = Math.min(100, Math.round((Number(entry.score || 0) / targetSteps) * 100));
                      const isMe = leaderboard.currentUserRank === idx + 1;
                      return (
                        <div
                          key={`${entry.participant}-${idx}`}
                          style={{
                            background: isMe ? '#fff7ed' : st.bg,
                            border: isMe ? '2px solid #f97316' : `1.5px solid ${st.border}`,
                            borderRadius: '12px',
                            padding: '1rem',
                            textAlign: 'center',
                          }}
                        >
                          <div style={{ fontSize: '1.65rem', lineHeight: 1 }}>{MEDALS[idx]}</div>
                          <div style={{ fontWeight: 700, fontSize: '0.95rem', color: isMe ? '#9a3412' : st.text, marginTop: '0.35rem' }}>
                            {entry.participant} {isMe && <span style={{ fontSize: '0.72rem', background: '#f97316', color: '#fff', padding: '0.1rem 0.4rem', borderRadius: '999px', marginLeft: '0.25rem' }}>You</span>}
                          </div>
                          <div style={{ fontSize: '1.15rem', fontWeight: 800, color: '#0f172a', margin: '0.25rem 0' }}>
                            {Number(entry.score || 0).toLocaleString()} <span style={{ fontSize: '0.75rem', fontWeight: 500, color: '#64748b' }}>{boardUnit}</span>
                          </div>
                          <div style={{ fontSize: '0.75rem', fontWeight: 600, color: isMe ? '#9a3412' : st.text }}>{pct}% of goal</div>
                        </div>
                      );
                    })}
                  </div>
                )}

                {/* Full Ranked Standings */}
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                  {standingsList.map((entry, idx) => {
                    const pct = Math.min(100, Math.round((Number(entry.score || 0) / targetSteps) * 100));
                    const isMe = leaderboard.currentUserRank === idx + 1;
                    return (
                      <div
                        key={`${entry.participant}-${idx}`}
                        style={{
                          background: isMe ? '#fff7ed' : '#ffffff',
                          border: isMe ? '2px solid #f97316' : '1px solid #e2e8f0',
                          borderRadius: '10px',
                          padding: '0.75rem 1rem',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '0.45rem',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem' }}>
                          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
                            <span style={{ fontWeight: 800, color: isMe || idx < 3 ? '#ea580c' : '#64748b', minWidth: '28px' }}>
                              #{idx + 1}
                            </span>
                            <span style={{ fontWeight: isMe ? 700 : 600, color: '#0f172a' }}>
                              {entry.participant}
                            </span>
                            {isMe && (
                              <span style={{ fontSize: '0.72rem', fontWeight: 700, background: '#f97316', color: '#ffffff', padding: '0.1rem 0.5rem', borderRadius: '999px' }}>
                                YOU
                              </span>
                            )}
                          </div>
                          <div style={{ fontSize: '0.88rem', fontWeight: 700, color: '#0f172a' }}>
                            {Number(entry.score || 0).toLocaleString()} / {Number(targetSteps).toLocaleString()} {boardUnit} ({pct}%)
                          </div>
                        </div>
                        <div style={{ width: '100%', height: '6px', background: isMe ? '#d1fae5' : '#f1f5f9', borderRadius: '999px', overflow: 'hidden' }}>
                          <div
                            style={{
                              width: `${pct}%`,
                              height: '100%',
                              background: isMe || idx === 0 ? '#f97316' : '#f97316',
                              borderRadius: '999px',
                              transition: 'width 0.3s ease',
                            }}
                          />
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            )}
          </div>
        )}
      </section>

      {/* OPT-IN RESEARCH COHORTS (MEMBERS ONLY) */}
      {member && (
      <section className="card" style={{ padding: '1.5rem' }}>
        <h2 style={{ margin: '0 0 0.35rem 0', fontSize: '1.25rem' }}>Opt-In Partner Analytics Cohorts</h2>
        <p className="sub-text" style={{ margin: '0 0 1rem 0', fontSize: '0.88rem' }}>
          Share your non-simulated sleep and step trends from the last 30 days with wellness partners. Results are k-anonymized (suppressed below 5 contributors). You may withdraw consent anytime.
        </p>

        {cohorts.length === 0 ? (
          <p className="sub-text">No opt-in cohorts available.</p>
        ) : (
          <div className="responsive-card-grid">
            {cohorts.map((cohort) => {
              const isJoined = Boolean(joinedCohorts[cohort.id]);
              return (
                <div
                  key={cohort.id}
                  className="card"
                  style={{
                    border: isJoined ? '1.5px solid #f97316' : '1px solid #e2e8f0',
                    padding: '1.15rem',
                    display: 'flex',
                    justifyContent: 'space-between',
                    alignItems: 'center',
                    gap: '0.75rem',
                    flexWrap: 'wrap',
                  }}
                >
                  <div>
                    <div style={{ fontSize: '0.75rem', fontWeight: 600, color: '#64748b' }}>{cohort.business}</div>
                    <strong style={{ fontSize: '1rem', color: '#0f172a', display: 'block' }}>{cohort.name}</strong>
                    {isJoined && (
                      <span style={{ display: 'inline-block', marginTop: '0.25rem', fontSize: '0.75rem', fontWeight: 600, color: '#ea580c' }}>
                        ✓ Consented · Sharing anonymized summary
                      </span>
                    )}
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem' }}>
                    {isJoined ? (
                      <button
                        type="button"
                        className="btn-outline btn-sm"
                        style={{ color: '#dc2626', borderColor: '#fca5a5' }}
                        disabled={busyId === `co-${cohort.id}`}
                        onClick={() => handleCohortAction(cohort, 'leave')}
                      >
                        {busyId === `co-${cohort.id}` ? 'Withdrawing...' : 'Withdraw Consent'}
                      </button>
                    ) : (
                      <button
                        type="button"
                        className="btn-outline btn-sm"
                        style={{ borderColor: '#f97316', color: '#ea580c' }}
                        disabled={busyId === `co-${cohort.id}`}
                        onClick={() => {
                          setCohortModalConsent(false);
                          setJoinModalCohort(cohort);
                        }}
                      >
                        Join Cohort
                      </button>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>
      )}

      {joinModalChallenge && (
        <div className="modal-overlay" onClick={() => setJoinModalChallenge(null)}>
          <div className="modal" style={{ maxWidth: '460px', width: '92%' }} onClick={(e) => e.stopPropagation()}>
            <h2 style={{ margin: '0 0 0.4rem 0', fontSize: '1.25rem' }}>Join "{joinModalChallenge.title}"</h2>
            <p className="sub-text" style={{ margin: '0 0 1rem 0', fontSize: '0.88rem' }}>
              Earn <strong>+50 Healthy360 Points</strong> upon joining and <strong>+150 bonus points</strong> when you hit the target ({Number(joinModalChallenge.target).toLocaleString()} {METRIC_META[joinModalChallenge.metric]?.unit || 'steps'}).
            </p>
            <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '10px', padding: '0.85rem', marginBottom: '1.15rem', cursor: 'pointer', fontSize: '0.86rem' }}>
              <input
                type="checkbox"
                checked={modalConsent}
                onChange={(e) => setModalConsent(e.target.checked)}
                style={{ width: 'auto', marginTop: '0.15rem' }}
              />
              <span>I consent to displaying my first name and non-simulated activity score on this challenge’s public leaderboard (withdraw anytime).</span>
            </label>
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button type="button" className="btn-outline" style={{ flex: 1 }} onClick={() => setJoinModalChallenge(null)}>Cancel</button>
              <button
                type="button"
                className="submit-btn"
                style={{ flex: 2 }}
                disabled={!modalConsent || busyId === `ch-${joinModalChallenge.id}`}
                onClick={async () => {
                  const ch = joinModalChallenge;
                  setJoinModalChallenge(null);
                  await handleJoinChallenge(ch);
                }}
              >
                Confirm & Join Challenge
              </button>
            </div>
          </div>
        </div>
      )}

      {joinModalCohort && (
        <div className="modal-overlay" onClick={() => setJoinModalCohort(null)}>
          <div className="modal" style={{ maxWidth: '460px', width: '92%' }} onClick={(e) => e.stopPropagation()}>
            <h2 style={{ margin: '0 0 0.4rem 0', fontSize: '1.25rem' }}>Join "{joinModalCohort.name}"</h2>
            <p className="sub-text" style={{ margin: '0 0 1rem 0', fontSize: '0.88rem' }}>
              Partner: <strong>{joinModalCohort.business}</strong>. Only k-anonymized (k &ge; 5) aggregate trends are shown; simulated logs are excluded.
            </p>
            <label style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', background: '#f8fafc', border: '1px solid #cbd5e1', borderRadius: '10px', padding: '0.85rem', marginBottom: '1.15rem', cursor: 'pointer', fontSize: '0.86rem' }}>
              <input
                type="checkbox"
                checked={cohortModalConsent}
                onChange={(e) => setCohortModalConsent(e.target.checked)}
                style={{ width: 'auto', marginTop: '0.15rem' }}
              />
              <span>I consent under the PDPA to contributing my anonymized 30-day activity summary to this cohort (withdraw anytime).</span>
            </label>
            <div style={{ display: 'flex', gap: '0.75rem' }}>
              <button type="button" className="btn-outline" style={{ flex: 1 }} onClick={() => setJoinModalCohort(null)}>Cancel</button>
              <button
                type="button"
                className="submit-btn"
                style={{ flex: 2 }}
                disabled={!cohortModalConsent || busyId === `co-${joinModalCohort.id}`}
                onClick={async () => {
                  const co = joinModalCohort;
                  setJoinModalCohort(null);
                  await handleCohortAction(co, 'join');
                }}
              >
                Confirm &amp; Join Cohort
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
